"""Compare portfolios for a single approved JD using direct technology evidence."""

from engine.application.evidence.scoring import requirement_groups


# FR4: a portfolio with evidence for none of the mandatory requirements keeps half its score.
MISSING_MANDATORY_FACTOR = 0.5


def technology_coverage(skills):
    mandatory = requirement_groups(skills, "MANDATORY")
    preferred = requirement_groups(skills, "PREFERRED")
    mandatory_covered = sum(any(skill["evidence"] for skill in group) for group in mandatory)
    preferred_covered = sum(any(skill["evidence"] for skill in group) for group in preferred)

    if mandatory and preferred:
        percentage = 70 * mandatory_covered / len(mandatory) + 30 * preferred_covered / len(preferred)
    elif mandatory or preferred:
        percentage = 100 * (mandatory_covered + preferred_covered) / (len(mandatory) + len(preferred))
    else:
        percentage = 0.0
    mandatory_missing = bool(mandatory) and mandatory_covered == 0
    factor = MISSING_MANDATORY_FACTOR if mandatory_missing else 1
    return dict(coverage_score=round(percentage, 2), ranking_score=round(percentage * factor, 2),
                mandatory_missing=mandatory_missing,
                mandatory_covered=mandatory_covered, mandatory_total=len(mandatory),
                preferred_covered=preferred_covered, preferred_total=len(preferred))


def rank_portfolios(results):
    comparable, incomplete = [], []
    for result in results:
        result.update(technology_coverage(result["skills_assessment"]))
        result["rank"] = None
        if result["skills_assessment"] and 0 < result["indexed_repositories"] == result["total_repositories"]:
            comparable.append(result)
        else:
            incomplete.append(result)

    def display_order(item):
        return item["candidate_name"].casefold(), item["candidate_id"]

    comparable.sort(key=lambda item: (-item["ranking_score"], *display_order(item)))
    incomplete.sort(key=display_order)
    previous = None
    for position, result in enumerate(comparable, 1):
        if result["ranking_score"] != previous:
            rank = position
            previous = result["ranking_score"]
        result["rank"] = rank
    return comparable + incomplete
