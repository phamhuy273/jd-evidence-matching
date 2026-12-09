package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.request.ExtractSkillsRequest;
import com.matching.contract.response.ExtractSkillsResponse;
import com.matching.contract.response.JobDetails;
import com.matching.infrastructure.persistence.entity.SkillSuggestion;
import com.matching.infrastructure.persistence.repository.SkillSuggestionRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Mono;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.concurrent.ConcurrentHashMap;

@Service
@RequiredArgsConstructor
class SkillSuggestionService {
    private final AiEngineGateway ai;
    private final SkillSuggestionRepository cache;
    private final ConcurrentHashMap<String, Mono<SkillSuggestion>> inFlight = new ConcurrentHashMap<>();

    SkillSuggestion forJob(JobDetails job) {
        var response = ai.skillCapabilities().block();
        String fingerprint = response == null || response.getData() == null ? null : response.getData().extractorFingerprint();
        String key = cacheKey(job, fingerprint);
        if (key == null) return generate(job);
        return inFlight.computeIfAbsent(key, k -> Mono.fromCallable(() ->
                        cache.findById(k).orElseGet(() -> generate(job)))
                .doFinally(signal -> inFlight.remove(k))
                .cache()).block();
    }

    private SkillSuggestion generate(JobDetails job) {
        var request = ExtractSkillsRequest.builder().jobTitle(job.title()).rawJdText(job.content()).build();
        var response = ai.extractSkills(request).block();
        var result = response == null ? null : response.getData();
        if (result == null || result.getSkills() == null) {
            throw new AppException(ErrorCode.INTERNAL_AI_ERROR, "Dịch vụ trích xuất chưa trả danh sách kỹ năng.");
        }
        // The generator may have rolled over between capabilities discovery and extraction.
        // Only the fingerprint actually returned with this result can identify its cache entry.
        String key = cacheKey(job, result.getExtractorFingerprint());
        var entry = new SkillSuggestion(key, result);
        if (key == null) return entry;
        try {
            return cache.saveAndFlush(entry);
        } catch (DataIntegrityViolationException race) {
            // Another backend instance may already have persisted the same input.
            return cache.findById(key).orElseThrow(() -> race);
        }
    }

    private static String cacheKey(JobDetails job, String fingerprint) {
        if (fingerprint == null || fingerprint.isBlank()) return null;
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            for (String part : new String[] {fingerprint, job.title(), job.content()}) {
                digest.update(part.getBytes(StandardCharsets.UTF_8));
                digest.update((byte) 0);
            }
            return HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException(error);
        }
    }
}
