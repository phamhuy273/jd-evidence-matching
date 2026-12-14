
package com.matching.api.controller;

import com.matching.application.service.PublicationService;
import com.matching.application.service.PublicationService.Opening;
import com.matching.application.service.PublicationService.OpeningSummary;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.JobDetails;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1")
@RequiredArgsConstructor
public class OpeningController {
    private final PublicationService publication;

    @PostMapping("/jobs/{id}/{action:publish|pause|resume|close}")
    public ApiResponse<JobDetails> transition(@PathVariable UUID id, @PathVariable String action,
                                               @RequestBody PublicationRequest request) {
        return ApiResponse.success(publication.transition(id, request.version(), action));
    }

    @GetMapping("/openings")
    public ApiResponse<List<OpeningSummary>> list(@RequestParam(defaultValue="") String q,
                                                  @RequestParam(defaultValue="") String level,
                                                  @RequestParam(defaultValue="") String skill,
                                                  @RequestParam(defaultValue="") String location,
                                                  @RequestParam(defaultValue="0") int page) {
        return ApiResponse.success(publication.list(q, level, skill, location, page));
    }

    @GetMapping("/openings/{id}")
    public ApiResponse<Opening> detail(@PathVariable UUID id) {
        return ApiResponse.success(publication.detail(id));
    }

    public record PublicationRequest(long version) {}
}
