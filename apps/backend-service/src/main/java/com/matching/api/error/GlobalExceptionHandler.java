package com.matching.api.error;

import lombok.extern.slf4j.Slf4j;
import org.springframework.http.ResponseEntity;
import org.springframework.orm.ObjectOptimisticLockingFailureException;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.validation.FieldError;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.multipart.MaxUploadSizeExceededException;
import com.matching.contract.response.ApiResponse;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;

import java.util.stream.Collectors;

@Slf4j
@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(ObjectOptimisticLockingFailureException.class)
    public ResponseEntity<ApiResponse<Object>> handleConcurrentUpdate(ObjectOptimisticLockingFailureException ex) {
        return handleAppException(new AppException(ErrorCode.CONFLICT));
    }

    @ExceptionHandler(HttpMessageNotReadableException.class)
    public ResponseEntity<ApiResponse<Object>> handleMalformedBody(HttpMessageNotReadableException ex) {
        return handleAppException(new AppException(ErrorCode.INVALID_INPUT_DATA, "Dữ liệu yêu cầu sai định dạng."));
    }

    @ExceptionHandler(AppException.class)
    public ResponseEntity<ApiResponse<Object>> handleAppException(AppException ex) {
        ErrorCode errorCode = ex.getErrorCode();
        log.warn("Nghiệp vụ trả về lỗi: {} - {}", errorCode.getStatus(), ex.getMessage());
        return ResponseEntity
                .status(errorCode.getHttpStatus())
                .body(ApiResponse.error(errorCode.getCode(), errorCode.getStatus(), ex.getMessage()));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiResponse<Object>> handleValidationException(MethodArgumentNotValidException ex) {
        String errorMessage = ex.getBindingResult().getFieldErrors().stream()
                .map(FieldError::getDefaultMessage)
                .distinct()
                .collect(Collectors.joining("; "));

        log.warn("Dữ liệu đầu vào không hợp lệ: {}", errorMessage);
        return ResponseEntity
                .badRequest()
                .body(ApiResponse.error(
                        ErrorCode.INVALID_INPUT_DATA.getCode(),
                        ErrorCode.INVALID_INPUT_DATA.getStatus(),
                        errorMessage
                ));
    }

    @ExceptionHandler(MaxUploadSizeExceededException.class)
    public ResponseEntity<ApiResponse<Object>> handleMaxUploadSizeException(MaxUploadSizeExceededException ex) {
        log.warn("Tệp tải lên vượt quá dung lượng cho phép: {}", ex.getMessage());
        return ResponseEntity
                .badRequest()
                .body(ApiResponse.error(
                        ErrorCode.INVALID_INPUT_DATA.getCode(),
                        ErrorCode.INVALID_INPUT_DATA.getStatus(),
                        "Tệp CV vượt quá dung lượng tối đa 10 MB. Vui lòng nén tệp PDF và thử lại."
                ));
    }

    @ExceptionHandler(org.springframework.web.server.ResponseStatusException.class)
    public ResponseEntity<ApiResponse<Object>> handleStatus(org.springframework.web.server.ResponseStatusException ex) {
        return ResponseEntity.status(ex.getStatusCode())
                .body(ApiResponse.error(ex.getStatusCode().value(), "REQUEST_FAILED", ex.getReason()));
    }

    @ExceptionHandler(org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ApiResponse<Object>> handleArgumentType() {
        return handleAppException(new AppException(ErrorCode.INVALID_INPUT_DATA, "Tham số yêu cầu không hợp lệ."));
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiResponse<Object>> handleGeneralException(Exception ex) {
        log.error("Lỗi không mong muốn trong hệ thống: ", ex);
        return ResponseEntity
                .internalServerError()
                .body(ApiResponse.error(
                        ErrorCode.INTERNAL_AI_ERROR.getCode(),
                        ErrorCode.INTERNAL_AI_ERROR.getStatus(),
                        "Có lỗi khi xử lý yêu cầu. Vui lòng thử lại."
                ));
    }
}
