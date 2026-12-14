package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.request.FilterSkillsRequest;
import com.matching.contract.response.ExtractSkillsResponse;
import com.matching.contract.response.ExtractSkillsResponse.ExcludedSkill;
import com.matching.contract.response.ExtractSkillsResponse.SkillItemDto;
import com.matching.contract.response.JobDetails;
import com.matching.infrastructure.persistence.entity.RequiredSkill;
import com.matching.infrastructure.persistence.entity.SkillSuggestion;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.stream.Collectors;
import java.util.stream.Stream;

@Service
@RequiredArgsConstructor
public class JobSkillService {

    private final JobCatalogService catalog;
    private final AiEngineGateway ai;
    private final SkillSuggestionService suggestions;
    private final TransactionTemplate transaction;
    private final jakarta.persistence.EntityManager entityManager;

    public JobDetails extract(UUID id) {
        return extract(id, false);
    }

    public JobDetails extract(UUID id, boolean refresh) {
        JobDetails draft = catalog.get(id);
        JobCatalogService.ensureDraft(draft.publicationStatus());
        if ("APPROVED".equals(draft.status()) && !refresh) return draft;
        if (draft.content().strip().split("(?U)\\s+").length < 100) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "JD cần tối thiểu 100 từ để phân tích.");
        }
        SkillSuggestion suggestion;
        try {
            suggestion = suggestions.forJob(draft);
        } catch (AppException error) {
            markManualReview(id, draft.revision());
            throw error;
        } catch (RuntimeException error) {
            markManualReview(id, draft.revision());
            throw new AppException(ErrorCode.INTERNAL_AI_ERROR, "Không kết nối được dịch vụ trích xuất kỹ năng.");
        }
        var result = suggestion.getSuggestion();
        String state = result.getSkills().isEmpty() ? "MANUAL_REVIEW_REQUIRED" : "PENDING_REVIEW";
        return replace(id, draft.revision(), result, state, suggestion.getInputKey());
    }

    public JobDetails approve(UUID id, long revision, List<SkillItemDto> skills) {
        if (skills == null || skills.isEmpty()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thêm ít nhất một kỹ năng trước khi xác nhận.");
        }
        JobDetails draft = catalog.get(id);
        JobCatalogService.ensureDraft(draft.publicationStatus());
        checkRevision(draft.revision(), revision);
        if (skills.size() > 20) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Chỉ duyệt tối đa 20 kỹ năng.");
        }
        for (var skill : skills) {
            if (skill == null || skill.getSkillName() == null || skill.getSkillName().isBlank()
                    || !List.of("MANDATORY", "PREFERRED").contains(skill.getImportance() == null ? "" : skill.getImportance())) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Kiểm tra tên kỹ năng và mức ưu tiên.");
            }
            if (skill.getCategory() == null || skill.getCategory().isBlank()) skill.setCategory("OTHER");
        }
        var response = ai.filterSkills(new FilterSkillsRequest(skills, draft.content(), true)).block();
        var result = response == null ? null : response.getData();
        if (result == null || result.getSkills() == null) {
            throw new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Bộ lọc kỹ năng chưa trả kết quả.");
        }
        if (result.getSkills().isEmpty()) {
            var exclusions = result.getExcludedSkills() == null ? Stream.<String>empty() : result.getExcludedSkills().stream()
                    .map(item -> item.skillName() + " (" + item.reason() + ")");
            var warnings = result.getReviewWarnings() == null ? Stream.<String>empty() : result.getReviewWarnings().stream()
                    .map(item -> item.skillName() + " (" + item.reason() + ")");
            String detail = Stream.concat(exclusions, warnings).distinct().limit(3).collect(Collectors.joining(", "));
            String message = "Chưa có kỹ năng đủ điều kiện. ";
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, message + (detail.isEmpty()
                    ? "Chọn công nghệ xuất hiện trong JD và có thể kiểm chứng bằng mã nguồn." : detail));
        }
        var exclusions = new LinkedHashMap<String, ExcludedSkill>();
        for (var item : draft.excludedSkills()) exclusions.put(item.skillName(), item);
        if (result.getExcludedSkills() != null) {
            for (var item : result.getExcludedSkills()) exclusions.put(item.skillName(), item);
        }
        for (var accepted : result.getSkills()) exclusions.remove(accepted.getSkillName());
        result.setExcludedSkills(List.copyOf(exclusions.values()));
        return replace(id, revision, result, "APPROVED", null);
    }

    private JobDetails markManualReview(UUID id, long revision) {
        return transaction.execute(status -> {
            var job = catalog.requireJobForUpdate(id);
            checkRevision(job.getRevision(), revision);
            if ("APPROVED".equals(job.getStatus())) return catalog.details(job);
            job.setStatus("MANUAL_REVIEW_REQUIRED");
            job.setRevision(job.getRevision() + 1);
            entityManager.flush();
            return catalog.details(job);
        });
    }

    private JobDetails replace(UUID id, long revision, ExtractSkillsResponse result, String state, String suggestionKey) {
        List<SkillItemDto> skills = result.getSkills();
        return transaction.execute(status -> {
            var job = catalog.requireJobForUpdate(id);
            if (suggestionKey != null && suggestionKey.equals(job.getLastSuggestionKey())
                    && state.equals(job.getStatus())) return catalog.details(job);
            checkRevision(job.getRevision(), revision);
            if (skills.size() > 20 || "APPROVED".equals(state) && job.getRawContent().strip().split("(?U)\\s+").length < 100) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Cần JD tối thiểu 100 từ và tối đa 20 kỹ năng.");
            }
            var names = new HashSet<String>();
            var entries = new ArrayList<RequiredSkill>();
            for (var skill : skills) {
                if (skill == null || skill.getSkillName() == null || skill.getSkillName().isBlank()
                        || skill.getSkillName().strip().length() > 100
                        || !names.add(skill.getSkillName().strip().toLowerCase(Locale.ROOT))
                        || !List.of("MANDATORY", "PREFERRED").contains(skill.getImportance() == null ? "" : skill.getImportance())) {
                    throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Kiểm tra tên kỹ năng, mục trùng và mức ưu tiên.");
                }
                String context = skill.getOriginalContext() == null ? "" : skill.getOriginalContext().strip();
                if (context.length() > 1000 || !job.getRawContent().contains(context)) {
                    throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Đoạn trích kỹ năng phải nằm trong JD.");
                }
                String category = skill.getCategory() == null ? "" : skill.getCategory().strip();
                if (category.length() > 50) {
                    throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Danh mục kỹ năng dài quá 50 ký tự.");
                }
                entries.add(RequiredSkill.builder().jobDescription(job).skillName(skill.getSkillName().strip())
                        .category(category.isEmpty() ? "OTHER" : category).importance(skill.getImportance())
                        .weight(BigDecimal.ONE).originalContext(context).alternativeGroup(skill.getAlternativeGroup()).build());
            }
            job.getRequiredSkills().clear();
            job.getRequiredSkills().addAll(entries);
            job.setExcludedSkills(result.getExcludedSkills() == null ? List.of() : result.getExcludedSkills());
            job.setReviewWarnings(result.getReviewWarnings() == null ? List.of() : result.getReviewWarnings());
            if (suggestionKey != null) job.setLastSuggestionKey(suggestionKey);
            job.setStatus(state);
            job.setRevision(job.getRevision() + 1);
            entityManager.flush();
            return catalog.details(job);
        });
    }

    private void checkRevision(long current, long expected) {
        if (current != expected) {
            throw new AppException(ErrorCode.CONFLICT, "JD đã thay đổi. Tải lại trước khi thao tác.");
        }
    }

    static SkillItemDto toDto(RequiredSkill skill) {
        return SkillItemDto.builder().skillName(skill.getSkillName()).category(skill.getCategory())
                .importance(skill.getImportance()).weight(skill.getWeight().doubleValue())
                .originalContext(skill.getOriginalContext()).alternativeGroup(skill.getAlternativeGroup()).build();
    }
}
