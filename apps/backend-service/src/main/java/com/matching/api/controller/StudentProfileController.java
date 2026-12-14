
package com.matching.api.controller;

import com.matching.application.service.StudentProfileService;
import com.matching.application.service.StudentProfileService.*;
import com.matching.contract.response.ApiResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1")
@RequiredArgsConstructor
public class StudentProfileController {
    private final StudentProfileService students;

    @GetMapping("/student/profile")
    public ApiResponse<Profile> profile() {
        return ApiResponse.success(students.profile());
    }

    @PutMapping("/student/profile")
    public ApiResponse<Profile> update(@Valid @RequestBody ProfileRequest request) {
        return ApiResponse.success(students.update(request.name(), request.email(), request.version(), request.repositories()));
    }

    @PostMapping("/student/cvs")
    @ResponseStatus(HttpStatus.CREATED)
    public ApiResponse<CvUpload> upload(@RequestParam("file") MultipartFile file) throws IOException {
        return ApiResponse.success(students.upload(file));
    }

    @GetMapping("/student/cvs/{id}")
    public ResponseEntity<byte[]> studentCv(@PathVariable UUID id) {
        return download(students.studentCv(id));
    }

    @GetMapping("/enterprise/applications/{id}/cv")
    public ResponseEntity<byte[]> employerCv(@PathVariable UUID id) {
        return download(students.employerCv(id));
    }

    private ResponseEntity<byte[]> download(CvFile file) {
        return ResponseEntity.ok().contentType(MediaType.APPLICATION_PDF)
                .header("Content-Disposition", ContentDisposition.attachment()
                        .filename(file.name(), StandardCharsets.UTF_8).build().toString())
                .body(file.content());
    }

    public record ProfileRequest(@NotBlank @Size(max=150) String name,
                                 @NotBlank @Email @Size(max=254) String email,
                                 @PositiveOrZero long version,
                                 @NotNull @Size(max=10) List<@NotBlank @Size(max=255) String> repositories) {}
}
