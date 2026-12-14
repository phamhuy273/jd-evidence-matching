package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.contract.request.SaveJobRequest;
import com.matching.contract.response.JobDetails;
import com.matching.contract.response.ExtractSkillsResponse.ReviewWarning;
import com.matching.infrastructure.persistence.entity.JobDescription;
import com.matching.infrastructure.persistence.repository.JobDescriptionRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.List;
import java.util.UUID;
import java.util.regex.Pattern;

@Service
@RequiredArgsConstructor
public class JobCatalogService {

    private static final int MAX_BYTES = 5 * 1024 * 1024;
    private static final Pattern ALTERNATIVE = Pattern.compile("\\b(?:hoặc|or|either)\\b", Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE);
    private final JobDescriptionRepository jobs;
    private final RecruitmentIdentity identity;

    @Transactional(readOnly = true)
    public List<JobDetails> list() {
        return jobs.findByOrganizationIdOrderByUpdatedAtDesc(identity.organization()).stream()
                .map(job -> new JobDetails(job.getId(), job.getTitle(), null, job.getLevel(),
                        job.getDeadline(), job.getStatus(), job.getRevision(), List.of(), List.of(), List.of(),
                        job.getPublicationStatus(), job.getVersion(), job.getLocation(), job.getWorkMode()))
                .toList();
    }

    @Transactional(readOnly = true)
    public JobDetails get(UUID id) {
        return details(requireJob(id));
    }

    @Transactional
    public JobDetails save(UUID id, SaveJobRequest request) {
        JobDescription job = id == null ? JobDescription.builder().domain("GENERAL").organizationId(identity.organization())
                .createdBy(identity.account().id()).build() : requireJobForUpdate(id);
        String title = Normalizer.normalize(request.title(), Normalizer.Form.NFC).strip();
        String content = Normalizer.normalize(request.content(), Normalizer.Form.NFC)
                .replace("\r\n", "\n").replace('\r', '\n')
                .replaceAll("[\\p{Cc}&&[^\\n\\t]]", "").strip();
        if (content.isBlank() || content.getBytes(StandardCharsets.UTF_8).length > MAX_BYTES) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Nội dung JD phải có văn bản và không vượt quá 5 MB.");
        }
        if (!request.confirmDuplicate() && jobs.existsDuplicateTitle(title, id, identity.organization())) {
            throw new AppException(ErrorCode.DUPLICATE_JOB_TITLE, "Tiêu đề đã tồn tại. Xác nhận để lưu.");
        }
        if (!content.equals(job.getRawContent()) || !title.equals(job.getTitle())) {
            job.getRequiredSkills().clear();
            job.setExcludedSkills(List.of());
            job.setReviewWarnings(List.of());
            job.setLastSuggestionKey(null);
            job.setStatus("DRAFT");
            job.setRevision(job.getRevision() + 1);
        }
        job.setTitle(title);
        job.setRawContent(content);
        job.setLevel(request.level());
        job.setDeadline(request.deadline());
        job.setLocation(request.location());
        job.setWorkMode(request.workMode());
        return details(jobs.saveAndFlush(job));
    }

    JobDescription requireJob(UUID id) {
        return jobs.findByIdAndOrganizationId(id, identity.organization()).orElseThrow(() -> new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Không tìm thấy JD."));
    }

    JobDescription requireJobForUpdate(UUID id) {
        identity.requireJob(id);
        JobDescription job = jobs.findForUpdate(id).orElseThrow(() -> new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Không tìm thấy JD."));
        ensureDraft(job.getPublicationStatus());
        return job;
    }

    static void ensureDraft(String publicationStatus) {
        if (!"DRAFT".equals(publicationStatus)) {
            throw new AppException(ErrorCode.CONFLICT, "Tin đã khóa nội dung. Hãy tạo tin mới nếu cần đổi yêu cầu.");
        }
    }

    JobDetails details(JobDescription job) {
        var skills = job.getRequiredSkills().stream().map(JobSkillService::toDto).toList();
        List<ReviewWarning> warnings = job.getReviewWarnings();
        if (warnings == null) {
            boolean legacyChoice = "APPROVED".equals(job.getStatus()) && ALTERNATIVE.matcher(job.getRawContent()).find()
                    && skills.stream().noneMatch(skill -> skill.getAlternativeGroup() != null);
            warnings = legacyChoice ? List.of(new ReviewWarning("Nhóm lựa chọn",
                    "JD đã duyệt theo quy tắc cũ và có cụm lựa chọn. Kiểm tra các kỹ năng rồi xác nhận lại để cập nhật độ phủ.")) : List.of();
        }
        return new JobDetails(job.getId(), job.getTitle(), job.getRawContent(), job.getLevel(), job.getDeadline(),
                job.getStatus(), job.getRevision(), skills, job.getExcludedSkills() == null ? List.of() : job.getExcludedSkills(), warnings,
                job.getPublicationStatus(), job.getVersion(), job.getLocation(), job.getWorkMode());
    }
}
