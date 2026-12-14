
package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.service.RecruitmentIdentity.Account;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AccountService implements UserDetailsService {
    private final JdbcTemplate database;
    private final PasswordEncoder encoder;

    @Override
    public Account loadUserByUsername(String email) {
        return database.query("""
                SELECT u.*, m.organization_id FROM users u
                LEFT JOIN organization_members m ON m.user_id=u.id WHERE u.email=?
                """, (rs, n) -> new Account(rs.getObject("id", UUID.class), rs.getString("email"),
                rs.getString("password_hash"), rs.getString("role"), rs.getObject("organization_id", UUID.class),
                rs.getBoolean("active")), normalize(email)).stream().findFirst()
                .orElseThrow(() -> new UsernameNotFoundException("Không tìm thấy tài khoản."));
    }

    @Transactional
    public void register(String email, String password, String name) {
        UUID id = create(email, password, "STUDENT");
        if (id == null) throw new AppException(ErrorCode.CONFLICT, "Email này đã có tài khoản.");
        database.update("INSERT INTO student_profiles(user_id,name,email) VALUES (?,?,?)",
                id, name.strip(), normalize(email));
    }

    @Transactional
    public void provisionEmployer(String email, String password, String company) {
        UUID id = create(email, password, "EMPLOYER");
        if (id == null) return;
        UUID organization = database.queryForObject(
                "INSERT INTO organizations(name) VALUES (?) RETURNING id", UUID.class, company.strip());
        database.update("INSERT INTO organization_members(user_id,organization_id) VALUES (?,?)", id, organization);
    }

    private UUID create(String email, String password, String role) {
        if (password.length() < 10 || password.getBytes(StandardCharsets.UTF_8).length > 72) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Mật khẩu cần ít nhất 10 ký tự và tối đa 72 byte.");
        }
        return database.query("""
                INSERT INTO users(email,password_hash,role) VALUES (?,?,?)
                ON CONFLICT (email) DO NOTHING RETURNING id
                """, (rs, n) -> rs.getObject(1, UUID.class), normalize(email), encoder.encode(password), role)
                .stream().findFirst().orElse(null);
    }

    static String normalize(String email) {
        return email.strip().toLowerCase(Locale.ROOT);
    }
}
