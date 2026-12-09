package com.matching.api.controller;

import com.matching.contract.response.SkillCapabilities;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.application.service.JobCatalogService;
import com.matching.application.service.JobSkillService;
import com.matching.contract.request.SaveJobRequest;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.ExtractSkillsResponse.SkillItemDto;
import com.matching.contract.response.JobDetails;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.List;
import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/jobs")
@RequiredArgsConstructor
public class JobCatalogController {
    private final JobCatalogService catalog;
    private final JobSkillService skills;
    private final AiEngineGateway ai;

    @GetMapping
    public ApiResponse<List<JobDetails>> list() {
        return ApiResponse.success(catalog.list());
    }

    @GetMapping("/skill-capabilities")
    public ApiResponse<SkillCapabilities> skillCapabilities() {
        return ai.skillCapabilities().block();
    }

    @GetMapping("/{id}")
    public ApiResponse<JobDetails> get(@PathVariable UUID id) {
        return ApiResponse.success(catalog.get(id));
    }

    @PostMapping
    public ApiResponse<JobDetails> create(@Valid @RequestBody SaveJobRequest request) {
        return ApiResponse.success(catalog.save(null, request));
    }

    @PutMapping("/{id}")
    public ApiResponse<JobDetails> update(@PathVariable UUID id, @Valid @RequestBody SaveJobRequest request) {
        return ApiResponse.success(catalog.save(id, request));
    }

    @PostMapping("/document")
    public ApiResponse<Map<String, String>> document(@RequestParam("file") MultipartFile file) {
        if (file.isEmpty() || file.getSize() > 5 * 1024 * 1024) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Tệp JD phải có nội dung và tối đa 5 MB.");
        }
        return ai.extractJobDocument(file).block();
    }

    @PostMapping("/{id}/skills/extract")
    public ApiResponse<JobDetails> extract(@PathVariable UUID id, @RequestParam(defaultValue = "false") boolean refresh) {
        return ApiResponse.success(skills.extract(id, refresh));
    }

    @PutMapping("/{id}/skills")
    public ApiResponse<JobDetails> approve(@PathVariable UUID id, @RequestBody SkillApproval request) {
        return ApiResponse.success(skills.approve(id, request.revision(), request.skills()));
    }

    public record SkillApproval(long revision, List<SkillItemDto> skills) {
    }
}
