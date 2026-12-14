
package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.stereotype.Service;

import java.util.UUID;

@Service
@RequiredArgsConstructor
public class RecruitmentIdentity {
    private final JdbcTemplate database;

    public Account account() {
        return (Account) SecurityContextHolder.getContext().getAuthentication().getPrincipal();
    }

    public UUID student() {
        return account().id();
    }

    public UUID organization() {
        UUID organizationId = account().organizationId();
        if (organizationId == null) {
            throw new org.springframework.web.server.ResponseStatusException(
                    org.springframework.http.HttpStatus.FORBIDDEN, "Tài khoản chưa được cấp quyền doanh nghiệp.");
        }
        return organizationId;
    }

    public void requireJob(UUID jobId) {
        require("SELECT EXISTS(SELECT 1 FROM job_descriptions WHERE id=? AND organization_id=?)", jobId);
    }

    public void requireRepository(UUID repoId) {
        require("""
                SELECT EXISTS(SELECT 1 FROM candidate_repositories r JOIN candidates c ON c.id=r.candidate_id
                 JOIN job_descriptions j ON j.id=c.jd_id
                 WHERE r.id=? AND j.organization_id=? AND c.status<>'WITHDRAWN')
                """, repoId);
    }

    public void requireEvaluation(UUID evaluationId) {
        require("""
                SELECT EXISTS(SELECT 1 FROM evaluation_results e JOIN candidates c ON c.id=e.candidate_id
                 JOIN job_descriptions j ON j.id=e.jd_id
                 WHERE e.id=? AND j.organization_id=? AND c.status<>'WITHDRAWN')
                """, evaluationId);
    }

    public void requireTask(UUID taskId) {
        require("""
                SELECT EXISTS(SELECT 1 FROM employer_tasks t JOIN job_descriptions j ON j.id=t.job_id
                 WHERE t.task_id=? AND j.organization_id=?)
                """, taskId);
    }

    private void require(String sql, UUID resource) {
        if (!Boolean.TRUE.equals(database.queryForObject(sql, Boolean.class, resource, organization()))) {
            throw new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Không tìm thấy tài nguyên.");
        }
    }

    public record Account(UUID id, String email, String password, String role, UUID organizationId, boolean active)
            implements org.springframework.security.core.userdetails.UserDetails {
        public String getUsername() { return email; }
        public String getPassword() { return password; }
        public boolean isEnabled() { return active; }
        public boolean isAccountNonExpired() { return true; }
        public boolean isAccountNonLocked() { return true; }
        public boolean isCredentialsNonExpired() { return true; }
        public java.util.Collection<? extends org.springframework.security.core.GrantedAuthority> getAuthorities() {
            return java.util.List.of(new org.springframework.security.core.authority.SimpleGrantedAuthority("ROLE_" + role));
        }
    }
}
