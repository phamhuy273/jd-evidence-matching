
package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.response.CvExtractResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Pattern;

@Service
@RequiredArgsConstructor
public class StudentProfileService {
    private static final Pattern GITHUB_REPOSITORY = Pattern.compile(
            "^https://github\\.com/([a-z0-9][a-z0-9-]{0,38})/([a-z0-9_.-]{1,100})/?$", Pattern.CASE_INSENSITIVE);
    private final JdbcTemplate database;
    private final RecruitmentIdentity identity;
    private final AiEngineGateway ai;

    @Transactional(readOnly = true, isolation = org.springframework.transaction.annotation.Isolation.REPEATABLE_READ)
    public Profile profile() {
        return read(identity.student(), false);
    }

    Profile read(UUID student, boolean lock) {
        var details = database.queryForObject("SELECT name,email,version FROM student_profiles WHERE user_id=?"
                        + (lock ? " FOR UPDATE" : ""), (rs, n) ->
                new Profile(rs.getString(1), rs.getString(2), rs.getLong(3), List.of(), List.of()), student);
        var repos = database.queryForList(
                "SELECT url FROM profile_repositories WHERE student_id=? ORDER BY url", String.class, student);
        var cvs = database.query("SELECT id,file_name FROM cv_documents WHERE student_id=? ORDER BY created_at DESC",
                (rs, n) -> new Cv(rs.getObject(1, UUID.class), rs.getString(2)), student);
        return new Profile(details.name(), details.email(), details.version(), repos, cvs);
    }

    @Transactional
    public Profile update(String name, String email, long version, List<String> repositories) {
        var urls = repositories.stream().map(StudentProfileService::canonicalRepo).distinct().toList();
        UUID student = identity.student();
        int saved = database.update("""
                UPDATE student_profiles SET name=?,email=?,version=version+1 WHERE user_id=? AND version=?
                """, name.strip(), email.strip(), student, version);
        if (saved == 0) throw new AppException(ErrorCode.CONFLICT, "Hồ sơ đã thay đổi. Hãy tải lại.");
        database.update("DELETE FROM profile_repositories WHERE student_id=?", student);
        for (String url : urls) database.update("INSERT INTO profile_repositories(student_id,url) VALUES (?,?)", student, url);
        return read(student, false);
    }

    public CvUpload upload(MultipartFile file) throws IOException {
        String filename = file.getOriginalFilename();
        if (filename == null || !filename.toLowerCase(Locale.ROOT).endsWith(".pdf")
                || file.getSize() > 10 * 1024 * 1024 || file.getSize() < 5) {
            throw invalid("Chọn PDF có nội dung và tối đa 10 MB.");
        }
        byte[] bytes = file.getBytes();
        if (!"%PDF-".equals(new String(bytes, 0, 5, StandardCharsets.US_ASCII))) {
            throw invalid("Tệp không có định dạng PDF.");
        }
        var parsed = ai.extractCv(file).block();
        if (parsed == null || parsed.getData() == null) throw invalid("Chưa đọc được nội dung PDF.");
        String safeName = filename.replaceAll("[^\\p{L}\\p{N} ._-]", "_");
        if (safeName.length() > 200) safeName = "CV.pdf";
        UUID id = database.queryForObject("""
                INSERT INTO cv_documents(student_id,file_name,sha256,content) VALUES (?,?,?,?) RETURNING id
                """, UUID.class, identity.student(), safeName, sha256(bytes), bytes);
        return new CvUpload(new Cv(id, safeName), parsed.getData());
    }

    public CvFile studentCv(UUID id) {
        return database.query("SELECT file_name,content FROM cv_documents WHERE id=? AND student_id=?",
                StudentProfileService::readCv, id, identity.student()).stream().findFirst()
                .orElseThrow(StudentProfileService::missing);
    }

    public CvFile employerCv(UUID applicationId) {
        return database.query("""
                SELECT v.file_name,v.content FROM candidates c JOIN job_descriptions j ON j.id=c.jd_id
                JOIN cv_documents v ON v.id=c.cv_document_id WHERE c.id=? AND j.organization_id=? AND c.status<>'WITHDRAWN'
                """, StudentProfileService::readCv, applicationId, identity.organization()).stream().findFirst()
                .orElseThrow(StudentProfileService::missing);
    }

    private static CvFile readCv(java.sql.ResultSet rs, int i) throws java.sql.SQLException {
        return new CvFile(rs.getString(1), rs.getBytes(2));
    }

    static String canonicalRepo(String url) {
        var match = GITHUB_REPOSITORY.matcher(url.strip());
        if (!match.matches()) throw invalid("Chỉ nhận URL dạng https://github.com/chutk/ten-repo.");
        String name = match.group(2).toLowerCase(Locale.ROOT).replaceFirst("\\.git$", "");
        if (name.isBlank() || name.equals(".") || name.equals("..")) throw invalid("Tên repository không hợp lệ.");
        return "https://github.com/" + match.group(1).toLowerCase(Locale.ROOT) + "/" + name;
    }

    private static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException ex) {
            throw new IllegalStateException(ex);
        }
    }

    static AppException invalid(String message) {
        return new AppException(ErrorCode.INVALID_INPUT_DATA, message);
    }

    static AppException missing() {
        return new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Không tìm thấy hồ sơ.");
    }

    public record Profile(String name, String email, long version, List<String> repositories, List<Cv> cvs) {}
    public record Cv(UUID id, String name) {}
    public record CvUpload(Cv cv, CvExtractResponse extracted) {}
    public record CvFile(String name, byte[] content) {}
}
