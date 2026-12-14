
package com.matching.configuration;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.service.AccountService;
import com.matching.contract.response.ApiResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.config.annotation.authentication.configuration.AuthenticationConfiguration;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;

@Configuration
public class RecruitmentSecurity {

    @Bean
    PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    AuthenticationManager authenticationManager(AuthenticationConfiguration configuration) throws Exception {
        return configuration.getAuthenticationManager();
    }

    @Bean
    HttpSessionSecurityContextRepository sessionContexts() {
        return new HttpSessionSecurityContextRepository();
    }

    @Bean
    SecurityFilterChain recruitmentApi(HttpSecurity http, ObjectMapper json,
                                      HttpSessionSecurityContextRepository contexts) throws Exception {
        http.securityMatcher("/api/**")
                .securityContext(context -> context.securityContextRepository(contexts))
                .requestCache(cache -> cache.disable())
                .authorizeHttpRequests(routes -> routes
                        .requestMatchers(HttpMethod.GET, "/api/v1/auth/csrf", "/api/v1/openings", "/api/v1/openings/*").permitAll()
                        .requestMatchers(HttpMethod.POST, "/api/v1/auth/register", "/api/v1/auth/login").permitAll()
                        .requestMatchers("/api/v1/jobs/**", "/api/v1/enterprise/**", "/api/v1/matching/**").hasRole("EMPLOYER")
                        .requestMatchers("/api/v1/student/**", "/api/v1/openings/*/application-preview",
                                "/api/v1/openings/*/applications").hasRole("STUDENT")
                        .requestMatchers(HttpMethod.GET, "/api/v1/evi/capabilities").authenticated()
                        .requestMatchers("/api/v1/auth/**", "/api/v1/cv/extract").authenticated()
                        .anyRequest().denyAll())
                .logout(logout -> logout.disable())
                .exceptionHandling(errors -> errors.authenticationEntryPoint((req, res, error) -> {
                    res.setStatus(401);
                    res.setContentType("application/json;charset=UTF-8");
                    json.writeValue(res.getWriter(), ApiResponse.error(401, "UNAUTHENTICATED", "Bạn cần đăng nhập."));
                }).accessDeniedHandler((req, res, error) -> {
                    res.setStatus(403);
                    res.setContentType("application/json;charset=UTF-8");
                    json.writeValue(res.getWriter(), ApiResponse.error(403, "FORBIDDEN", "Yêu cầu không được phép."));
                }));
        return http.build();
    }

    @Bean
    ApplicationRunner provisionEmployer(AccountService accounts,
                                         @Value("${RECRUITMENT_EMPLOYER_EMAIL:}") String email,
                                         @Value("${RECRUITMENT_EMPLOYER_PASSWORD:}") String password,
                                         @Value("${RECRUITMENT_EMPLOYER_NAME:}") String name) {
        return args -> {
            if (!email.isBlank() && !password.isBlank() && !name.isBlank()) {
                accounts.provisionEmployer(email, password, name);
            }
        };
    }
}
