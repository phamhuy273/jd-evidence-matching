package com.matching.infrastructure.persistence.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;
import com.matching.infrastructure.persistence.entity.RepositoryEntity;

import java.util.Optional;
import java.util.UUID;

@Repository
public interface RepositoryEntityRepository extends JpaRepository<RepositoryEntity, UUID> {
    Optional<RepositoryEntity> findFirstByRepoUrlAndCommitHashOrderByLastParsedAtDesc(String repoUrl, String commitHash);
}
