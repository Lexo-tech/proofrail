from app.models.agent import Agent, AgentStatus


CAPABILITY_KEYWORDS = {
    "fastapi": "fastapi",
    "python": "python",
    "mongodb": "mongodb",
    "database": "mongodb",
    "html": "html",
    "css": "css",
    "javascript": "javascript",
    "react": "react",
    "responsive": "responsive-design",
    "landing": "landing-pages",
    "website": "html",
    "frontend": "frontend-development",
}


def required_capabilities_from_requirements(requirements: list[str]) -> list[str]:
    text = " ".join(requirements).lower()
    return sorted({capability for keyword, capability in CAPABILITY_KEYWORDS.items() if keyword in text})


def match_agents_by_capabilities(
    agents: list[Agent],
    requested_capabilities: list[str],
) -> list[dict]:
    requested = {capability.strip().lower() for capability in requested_capabilities if capability.strip()}
    matches = []
    for agent in agents:
        available = {capability.strip().lower() for capability in agent.capabilities}
        available_aliases = available | {
            capability.replace(" ", "-") for capability in available
        }
        matched = sorted(requested & available_aliases)
        missing = sorted(requested - available_aliases)
        score = round(len(matched) / len(requested) * 100, 2) if requested else 0
        matches.append({
            "agent_id": agent.agent_id,
            "matched_capabilities": matched,
            "missing_capabilities": missing,
            "match_score": score,
            "status": "matched" if not missing and agent.status == AgentStatus.active else "partial" if matched and agent.status == AgentStatus.active else "unavailable",
        })
    return sorted(matches, key=lambda match: match["match_score"], reverse=True)


def find_agents_by_capabilities(
    agents: list[Agent],
    requested_capabilities: list[str],
) -> list[Agent]:
    requested = {capability.strip().lower() for capability in requested_capabilities if capability.strip()}
    if not requested:
        return []

    matches = []
    for agent in agents:
        if agent.status != AgentStatus.active:
            continue

        available = {capability.strip().lower() for capability in agent.capabilities}
        if requested.issubset(available):
            matches.append(agent)

    return matches
