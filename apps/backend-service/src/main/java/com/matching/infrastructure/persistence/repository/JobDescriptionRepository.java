package com.matching.infrastructure.persistence.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import jakarta.persistence.LockModeType;
import java.util.Optional;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import java.util.List;
import org.springframework.stereotype.Repository;
import com.matching.infrastructure.persistence.entity.JobDescription;

import java.util.UUID;

@Repository
public interface JobDescriptionRepository extends JpaRepository<JobDescription, UUID> {
    List<JobDescription> findByOrganizationIdOrderByUpdatedAtDesc(UUID organizationId);

    Optional<JobDescription> findByIdAndOrganizationId(UUID id, UUID organizationId);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select job from JobDescription job where job.id = :id")
    Optional<JobDescription> findForUpdate(@Param("id") UUID id);

    @Query("""
            select count(job) > 0 from JobDescription job
            where job.organizationId = :organizationId and lower(job.title) = lower(:title) and (:id is null or job.id <> :id)
            """)
    boolean existsDuplicateTitle(@Param("title") String title, @Param("id") UUID id, @Param("organizationId") UUID organizationId);
}
