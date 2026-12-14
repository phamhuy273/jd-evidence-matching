package com.matching.api.voice;

import com.matching.application.service.LivePracticeTickets;
import com.matching.application.service.LivePracticeTickets.Grant;
import com.matching.application.service.RecruitmentIdentity.Account;
import com.matching.configuration.EviProperties;
import jakarta.servlet.http.HttpSession;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.*;
import org.springframework.web.socket.handler.AbstractWebSocketHandler;
import org.springframework.web.socket.handler.ConcurrentWebSocketSessionDecorator;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.WebSocket;
import java.nio.ByteBuffer;
import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

@Component
public class LivePracticeSocket extends AbstractWebSocketHandler {
    public static final String LOGIN_SESSION = "eviLoginSession";
    private final LivePracticeTickets tickets;
    private final EviProperties properties;
    private final URI upstreamUri;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build();
    private final ConcurrentMap<UUID, Relay> active = new ConcurrentHashMap<>();
    private final ConcurrentMap<String, Relay> sockets = new ConcurrentHashMap<>();

    public LivePracticeSocket(LivePracticeTickets tickets, EviProperties properties,
                              @Value("${ai-engine.url}") String aiEngineUrl) {
        this.tickets = tickets;
        this.properties = properties;
        this.upstreamUri = URI.create(aiEngineUrl.replaceFirst("^http", "ws").replaceFirst("/+$", "")
                + "/api/v1/internal/interviews/voice/live");
    }

    @Override
    public void afterConnectionEstablished(WebSocketSession session) throws IOException {
        if (!(session.getPrincipal() instanceof Authentication auth) || !(auth.getPrincipal() instanceof Account)
                || !auth.isAuthenticated()) {
            session.close(CloseStatus.POLICY_VIOLATION);
            return;
        }
        session.setTextMessageSizeLimit(100);
        session.setBinaryMessageSizeLimit(3200);
        CompletableFuture.delayedExecutor(10, TimeUnit.SECONDS).execute(() -> {
            if (!sockets.containsKey(session.getId())) {
                try { session.close(CloseStatus.POLICY_VIOLATION); } catch (IOException ignored) {}
            }
        });
    }

    @Override
    protected void handleTextMessage(WebSocketSession session, TextMessage message) throws IOException {
        Relay relay = sockets.get(session.getId());
        if (relay != null) {
            if (!"finish".equals(message.getPayload()) || relay.finished || !relay.authorize()) {
                relay.close(CloseStatus.POLICY_VIOLATION);
                return;
            }
            relay.finished = true;
            relay.sendText();
            return;
        }
        if (!loggedIn(session)) {
            session.close(CloseStatus.POLICY_VIOLATION);
            return;
        }
        Account account = (Account) ((Authentication) session.getPrincipal()).getPrincipal();
        Grant grant;
        try {
            grant = tickets.consume(UUID.fromString(message.getPayload()), account.id());
        } catch (IllegalArgumentException invalid) {
            grant = null;
        }
        if (grant == null) {
            session.close(CloseStatus.POLICY_VIOLATION);
            return;
        }
        relay = new Relay(session, grant);
        if (active.putIfAbsent(grant.session(), relay) != null) {
            session.close(CloseStatus.POLICY_VIOLATION);
            return;
        }
        sockets.put(session.getId(), relay);
        relay.open();
    }

    @Override
    protected void handleBinaryMessage(WebSocketSession session, BinaryMessage message) throws IOException {
        Relay relay = sockets.get(session.getId());
        if (relay == null || relay.finished || !relay.authorize()) {
            session.close(CloseStatus.POLICY_VIOLATION);
            return;
        }
        relay.sendBinary(message.getPayload());
    }

    @Override
    public void afterConnectionClosed(WebSocketSession session, CloseStatus status) {
        Relay relay = sockets.get(session.getId());
        if (relay != null) relay.close(status);
    }

    @Override
    public void handleTransportError(WebSocketSession session, Throwable exception) throws IOException {
        Relay relay = sockets.get(session.getId());
        if (relay != null) relay.close(CloseStatus.SERVER_ERROR);
        else session.close(CloseStatus.SERVER_ERROR);
    }

    private boolean loggedIn(WebSocketSession socket) {
        try {
            if (!(socket.getAttributes().get(LOGIN_SESSION) instanceof HttpSession session)) return false;
            return session.getAttribute(HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY) != null;
        } catch (IllegalStateException expired) {
            return false;
        }
    }

    private class Relay implements WebSocket.Listener {
        final WebSocketSession downstream;
        final Grant grant;
        final AtomicBoolean closed = new AtomicBoolean();
        final StringBuilder reply = new StringBuilder();
        volatile WebSocket upstream;
        volatile boolean finished;
        volatile long recheckAt;
        private CompletableFuture<WebSocket> sending;

        Relay(WebSocketSession session, Grant grant) {
            downstream = new ConcurrentWebSocketSessionDecorator(session, 4000, 32768);
            this.grant = grant;
        }

        void open() {
            http.newWebSocketBuilder().connectTimeout(Duration.ofSeconds(8))
                    .header("X-Internal-Token", properties.getInternalToken())
                    .buildAsync(upstreamUri, this)
                    .exceptionally(error -> { close(CloseStatus.SERVER_ERROR); return null; });
            monitor();
            CompletableFuture.delayedExecutor(85, TimeUnit.SECONDS).execute(() -> close(CloseStatus.NORMAL));
        }

        void monitor() {
            CompletableFuture.delayedExecutor(1, TimeUnit.SECONDS).execute(() -> {
                if (closed.get()) return;
                try {
                    if (authorize()) monitor();
                    else close(CloseStatus.POLICY_VIOLATION);
                } catch (RuntimeException unavailable) {
                    close(CloseStatus.SERVER_ERROR);
                }
            });
        }

        synchronized boolean authorize() {
            if (closed.get() || !loggedIn(downstream)) return false;
            long now = System.nanoTime();
            if (now < recheckAt) return true;
            if (!tickets.isCurrent(grant)) return false;
            recheckAt = now + 500_000_000;
            return true;
        }

        synchronized void sendBinary(ByteBuffer data) {
            if (!canSend()) return;
            // Send an owned copy because the container can reuse frame buffers.
            byte[] copy = new byte[data.remaining()];
            data.get(copy);
            sending = upstream.sendBinary(ByteBuffer.wrap(copy), true);
            sending.exceptionally(error -> { close(CloseStatus.SERVER_ERROR); return null; });
        }

        synchronized void sendText() {
            if (!canSend()) return;
            sending = upstream.sendText("finish", true);
            sending.exceptionally(error -> { close(CloseStatus.SERVER_ERROR); return null; });
        }

        private boolean canSend() {
            if (upstream != null && !closed.get() && (sending == null || sending.isDone())) return true;
            close(CloseStatus.SERVER_ERROR);
            return false;
        }

        @Override
        public void onOpen(WebSocket socket) {
            upstream = socket;
            if (closed.get()) socket.abort();
            else socket.request(1);
        }

        @Override
        public CompletionStage<?> onText(WebSocket socket, CharSequence data, boolean last) {
            if (!authorize() || reply.length() + data.length() > 16384) {
                close(CloseStatus.POLICY_VIOLATION);
                return null;
            }
            reply.append(data);
            if (last) {
                try { downstream.sendMessage(new TextMessage(reply.toString())); }
                catch (IOException | IllegalStateException error) { close(CloseStatus.SERVER_ERROR); }
                reply.setLength(0);
            }
            socket.request(1);
            return null;
        }

        @Override
        public CompletionStage<?> onClose(WebSocket socket, int code, String reason) {
            close(code == 1000 ? CloseStatus.NORMAL : CloseStatus.SERVER_ERROR);
            return null;
        }

        @Override
        public void onError(WebSocket socket, Throwable error) {
            close(CloseStatus.SERVER_ERROR);
        }

        void close(CloseStatus status) {
            if (!closed.compareAndSet(false, true)) return;
            active.remove(grant.session(), this);
            sockets.remove(downstream.getId(), this);
            if (upstream != null) upstream.abort();
            try { downstream.close(status); } catch (IOException ignored) {}
        }
    }
}
