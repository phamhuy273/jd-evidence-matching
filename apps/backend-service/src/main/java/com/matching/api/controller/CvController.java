package com.matching.api.controller;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.CvExtractResponse;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;

@RestController
@RequestMapping("/api/v1/cv")
@RequiredArgsConstructor
@Tag(name = "CV Processing", description = "Tiếp nhận CV PDF và bóc tách tên ứng viên, liên kết kho GitHub")
public class CvController {

    private final AiEngineGateway aiEngineClient;

    @PostMapping(value = "/extract", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    @Operation(summary = "Bóc tách thông tin ứng viên và liên kết GitHub từ file CV PDF")
    public ResponseEntity<ApiResponse<CvExtractResponse>> extractCv(
            @RequestParam("file") MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Vui lòng chọn tệp CV PDF trước khi tải lên.");
        }
        String filename = file.getOriginalFilename();
        if (filename == null || !filename.toLowerCase().endsWith(".pdf")) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Hệ thống hiện chỉ hỗ trợ tệp CV định dạng PDF (.pdf).");
        }

        ApiResponse<CvExtractResponse> response = aiEngineClient.extractCv(file).block();
        if (response == null) {
            throw new AppException(ErrorCode.INTERNAL_AI_ERROR, "AI Engine không phản hồi khi đọc tệp CV.");
        }
        return ResponseEntity.ok(response);
    }
}
