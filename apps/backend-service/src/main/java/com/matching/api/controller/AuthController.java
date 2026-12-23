
package com.matching.api.controller;

import com.matching.application.service.AccountService;
import com.matching.application.service.RecruitmentIdentity;
import com.matching.application.service.RecruitmentIdentity.Account;
import com.matching.contract.response.ApiResponse;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/auth")
@RequiredArgsConstructor
public class AuthController {
    private final AccountService accounts;
    private final AuthenticationManager authentication;
    private final HttpSessionSecurityContextRepository contexts;
    private final RecruitmentIdentity identity;

    @GetMapping("/csrf")
    public ApiResponse<Map<String, String>> csrf(CsrfToken token) {
        return ApiResponse.success(Map.of("token", token.getToken()));
    }

    @PostMapping("/register")
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<Map<String, Boolean>> register(@Valid @RequestBody Registration input) {
        accounts.register(input.email(), input.password(), input.name());
        return ApiResponse.success(Map.of("registered", true));
    }

    @PostMapping("/login")
    public ApiResponse<SessionAccount> login(@Valid @RequestBody Credentials input,
                                             HttpServletRequest request, HttpServletResponse response) {
        try {
            var authenticated = authentication.authenticate(
                    UsernamePasswordAuthenticationToken.unauthenticated(input.email(), input.password()));
            var account = (Account) authenticated.getPrincipal();
            var sessionAccount = new Account(account.id(), account.email(), null, account.role(),
                    account.organizationId(), account.active());
            request.getSession(true);
            request.changeSessionId();
            var context = SecurityContextHolder.createEmptyContext();
            context.setAuthentication(UsernamePasswordAuthenticationToken.authenticated(
                    sessionAccount, null, authenticated.getAuthorities()));
            SecurityContextHolder.setContext(context);
            contexts.saveContext(context, request, response);
            return ApiResponse.success(view(sessionAccount));
        } catch (AuthenticationException failure) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Email hoặc mật khẩu không đúng.");
        }
    }

    @GetMapping("/me")
    public ApiResponse<SessionAccount> me() {
        return ApiResponse.success(view(identity.account()));
    }

    @PostMapping("/logout")
    public ApiResponse<Map<String, Boolean>> logout(HttpServletRequest request) {
        var session = request.getSession(false);
        if (session != null) session.invalidate();
        SecurityContextHolder.clearContext();
        return ApiResponse.success(Map.of("loggedOut", true));
    }

    private SessionAccount view(Account user) {
        return new SessionAccount(user.id(), user.email(), user.role());
    }

    public record Credentials(@NotBlank @Email @Size(max=254) String email,
                              @NotBlank @Size(max=72) String password) {}
    public record Registration(@NotBlank @Email @Size(max=254) String email,
                               @NotBlank @Size(min=10,max=72,message="Mật khẩu cần từ {min} đến {max} ký tự.") String password,
                               @NotBlank @Size(max=150) String name) {}
    public record SessionAccount(UUID id, String email, String role) {}
}
