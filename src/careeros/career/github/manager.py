"""Profile management: plan and execute pin/star/follow actions.

Safety model: all mutations are dry-run by default.  Real mutations
require the caller to pass ``dry_run=False`` (CLI: ``--apply``).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .models import ManagePlan, ProfileAction

if TYPE_CHECKING:
    from .client import GitHubClient
    from .models import GitHubProfile, GitHubRepo, ProfileAssessment

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MAX_PINS = 6

_ML_AI_TOPICS: set[str] = {
    "machine-learning",
    "deep-learning",
    "ml",
    "ai",
    "artificial-intelligence",
    "nlp",
    "computer-vision",
    "data-science",
    "pytorch",
    "tensorflow",
    "transformers",
    "llm",
    "mlops",
    "data-engineering",
    "neural-network",
}

_ML_AI_KEYWORDS: set[str] = {
    "machine learning",
    "deep learning",
    "ml",
    "ai",
    "nlp",
    "pytorch",
    "tensorflow",
    "transformers",
    "llm",
    "mlops",
    "data engineering",
    "data science",
    "neural network",
    "computer vision",
}

# GraphQL mutation for pinning / unpinning items
_PIN_MUTATION = """
mutation($itemId: ID!) {
  addPinnedItem(input: {pinnableItemId: $itemId}) {
    pinnedItem { ... on Repository { name } }
  }
}
"""

_UNPIN_MUTATION = """
mutation($itemId: ID!) {
  removePinnedItem(input: {pinnableItemId: $itemId}) {
    unpinnedItem { ... on Repository { name } }
  }
}
"""

_REPO_ID_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) { id }
}
"""


# ---------------------------------------------------------------------------
# Plan generation
# ---------------------------------------------------------------------------


def plan_profile_updates(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
) -> ManagePlan:
    """Generate recommended profile actions based on assessment.

    Analyses pinned repos, starred repos, and social signals from the
    assessment to produce a prioritised list of actions.
    """
    actions: list[ProfileAction] = []

    actions.extend(_plan_pin_actions(profile, assessment))
    actions.extend(_plan_star_actions(profile, assessment))
    actions.extend(_plan_follow_actions(profile, assessment))

    # Sort by priority: high > medium > low
    priority_order = {"high": 0, "medium": 1, "low": 2}
    actions.sort(key=lambda a: priority_order.get(a.priority, 3))

    return ManagePlan(actions=actions, assessment=assessment)


# ---------------------------------------------------------------------------
# Pin planning
# ---------------------------------------------------------------------------


def _repo_relevance_score(repo: GitHubRepo) -> float:
    """Score a repo for ML/AI pin-worthiness (higher is better)."""
    score = 0.0

    # Topic relevance
    topic_hits = sum(1 for t in repo.topics if t.lower() in _ML_AI_TOPICS)
    score += topic_hits * 10.0

    # Description relevance
    desc = f"{repo.name} {repo.description}".lower()
    kw_hits = sum(1 for kw in _ML_AI_KEYWORDS if kw in desc)
    score += kw_hits * 5.0

    # Stars signal community recognition
    score += min(repo.stars, 100) * 0.5

    # Recency boost (pushed_at starts with year)
    if repo.pushed_at and repo.pushed_at[:4] >= "2025":
        score += 15.0
    elif repo.pushed_at and repo.pushed_at[:4] >= "2024":
        score += 8.0

    # Python / ML language boost
    lang = (repo.language or "").lower()
    if lang in ("python", "jupyter notebook"):
        score += 5.0

    return score


def _plan_pin_actions(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
) -> list[ProfileAction]:
    """Recommend repos to pin (and unpin) for ML/AI visibility."""
    actions: list[ProfileAction] = []
    current_pins = set(profile.pinned_repos)

    # Score all non-fork, public repos
    candidates: list[tuple[GitHubRepo, float]] = []
    for repo in profile.repos:
        if repo.is_fork or repo.visibility != "public":
            continue
        score = _repo_relevance_score(repo)
        candidates.append((repo, score))

    candidates.sort(key=lambda x: x[1], reverse=True)
    ideal_pins = [repo.name for repo, _ in candidates[:_MAX_PINS]]

    # Suggest unpinning repos not in ideal set
    for pinned in current_pins:
        if pinned not in ideal_pins:
            actions.append(
                ProfileAction(
                    action="unpin",
                    target=pinned,
                    reason=(
                        f"'{pinned}' is not among the top {_MAX_PINS} "
                        f"ML/AI-relevant repos; unpin to make room."
                    ),
                    priority="medium",
                )
            )

    # Suggest pinning repos that should be pinned
    for repo_name in ideal_pins:
        if repo_name not in current_pins:
            # Find the repo to explain why
            repo_obj = next((r for r in profile.repos if r.name == repo_name), None)
            reason_parts: list[str] = [
                f"Pin '{repo_name}' to showcase ML/AI competence."
            ]
            if repo_obj:
                if repo_obj.stars > 0:
                    reason_parts.append(f"{repo_obj.stars} stars.")
                topic_hits = [t for t in repo_obj.topics if t.lower() in _ML_AI_TOPICS]
                if topic_hits:
                    reason_parts.append(f"Topics: {', '.join(topic_hits[:3])}.")
            actions.append(
                ProfileAction(
                    action="pin",
                    target=repo_name,
                    reason=" ".join(reason_parts),
                    priority="high",
                )
            )

    # Cap total pin actions at _MAX_PINS
    pin_actions = [a for a in actions if a.action == "pin"]
    if len(pin_actions) > _MAX_PINS:
        # Keep only top _MAX_PINS pin actions (already sorted by priority)
        excess = pin_actions[_MAX_PINS:]
        actions = [a for a in actions if a not in excess]

    return actions


# ---------------------------------------------------------------------------
# Star planning
# ---------------------------------------------------------------------------


def _plan_star_actions(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
) -> list[ProfileAction]:
    """Recommend repos to star or unstar for ML/AI signal."""
    actions: list[ProfileAction] = []

    # Check if ML community signal is weak/missing
    ml_signal_weak = any(
        s.name == "ml_community" and s.status in ("weak", "missing")
        for s in assessment.signals
    )

    if ml_signal_weak:
        # Suggest starring well-known ML repos the user actively uses
        # Infer from repo topics and languages
        user_tech: set[str] = set()
        for repo in profile.repos:
            for topic in repo.topics:
                user_tech.add(topic.lower())
            if repo.language:
                user_tech.add(repo.language.lower())

        # Suggest popular ML repos based on user's tech
        ml_suggestions = _suggest_ml_stars(user_tech, profile.starred_repos)
        for name, reason in ml_suggestions:
            actions.append(
                ProfileAction(
                    action="star",
                    target=name,
                    reason=reason,
                    priority="medium",
                )
            )

    # Suggest unstarring irrelevant repos (very conservative)
    # Only flag repos that are clearly non-technical
    starred = profile.starred_repos
    if len(starred) > 50:
        # Flag repos with no ML/AI relevance from the tail
        non_ml = [
            s
            for s in starred
            if not any(
                kw in s.lower()
                for kw in ("ml", "ai", "learn", "torch", "tensor", "data")
            )
        ]
        if len(non_ml) > 20:
            actions.append(
                ProfileAction(
                    action="unstar",
                    target=f"{len(non_ml)} non-ML repos",
                    reason=(
                        "Consider pruning starred repos to strengthen "
                        "ML/AI community signal."
                    ),
                    priority="low",
                )
            )

    return actions


def _suggest_ml_stars(
    user_tech: set[str],
    already_starred: list[str],
) -> list[tuple[str, str]]:
    """Return (repo_full_name, reason) pairs for ML repos to star."""
    starred_lower = {s.lower() for s in already_starred}

    # Well-known ML/AI repos mapped to the tech they relate to
    suggestions_db: list[tuple[str, str, set[str]]] = [
        (
            "pytorch/pytorch",
            "Star PyTorch -- the leading ML framework for research and production.",
            {"python", "pytorch", "machine-learning", "deep-learning"},
        ),
        (
            "huggingface/transformers",
            "Star Transformers -- essential for NLP and LLM work.",
            {"python", "nlp", "transformers", "llm"},
        ),
        (
            "scikit-learn/scikit-learn",
            "Star scikit-learn -- foundational ML library for Python.",
            {"python", "machine-learning", "data-science", "sklearn"},
        ),
        (
            "mlflow/mlflow",
            "Star MLflow -- standard MLOps experiment tracking.",
            {"python", "mlops", "machine-learning"},
        ),
        (
            "ray-project/ray",
            "Star Ray -- distributed computing for ML workloads.",
            {"python", "machine-learning", "data-engineering"},
        ),
    ]

    results: list[tuple[str, str]] = []
    for repo, reason, related_tech in suggestions_db:
        if repo.lower() in starred_lower:
            continue
        # Only suggest if user's tech overlaps
        if user_tech & related_tech:
            results.append((repo, reason))

    return results[:5]


# ---------------------------------------------------------------------------
# Follow planning
# ---------------------------------------------------------------------------


def _plan_follow_actions(
    profile: GitHubProfile,
    assessment: ProfileAssessment,
) -> list[ProfileAction]:
    """Suggest ML/AI engineers to follow based on contribution repos."""
    actions: list[ProfileAction] = []

    # Check if follower signal is weak
    follower_weak = any(
        s.name == "followers_ratio" and s.status in ("weak", "missing")
        for s in assessment.signals
    )

    if not follower_weak:
        return actions

    # Extract unique repo owners from contributions (external orgs)
    external_orgs: set[str] = set()
    for contrib in profile.contributions:
        repo = contrib.repo
        if "/" in repo:
            owner = repo.split("/")[0]
            if owner.lower() != profile.username.lower():
                external_orgs.add(owner)

    for org in sorted(external_orgs)[:3]:
        actions.append(
            ProfileAction(
                action="follow",
                target=org,
                reason=(
                    f"Follow '{org}' -- you contributed to their repos, "
                    f"which signals ML/AI community engagement."
                ),
                priority="low",
            )
        )

    return actions


# ---------------------------------------------------------------------------
# Plan execution
# ---------------------------------------------------------------------------


def execute_plan(
    client: GitHubClient,
    plan: ManagePlan,
    *,
    dry_run: bool = True,
) -> list[tuple[ProfileAction, bool]]:
    """Execute actions from a plan.

    Parameters
    ----------
    client:
        Authenticated GitHub API client.
    plan:
        The :class:`ManagePlan` to execute.
    dry_run:
        When ``True`` (default), log actions but make no API calls.

    Returns
    -------
    list[tuple[ProfileAction, bool]]
        Each action paired with its success status.
    """
    results: list[tuple[ProfileAction, bool]] = []

    for action in plan.actions:
        if dry_run:
            logger.info(
                "[DRY-RUN] Would %s: %s -- %s",
                action.action,
                action.target,
                action.reason,
            )
            results.append((action, True))
            continue

        success = _execute_action(client, action, plan.assessment.username)
        results.append((action, success))

    return results


def _execute_action(
    client: GitHubClient,
    action: ProfileAction,
    username: str,
) -> bool:
    """Execute a single profile action via the GitHub API."""
    try:
        if action.action == "star":
            return client.put(f"/user/starred/{action.target}")

        if action.action == "unstar":
            # Bulk unstar hint is informational; skip API call
            if " " in action.target:
                logger.info("Skipping bulk unstar hint: %s", action.target)
                return True
            return client.delete(f"/user/starred/{action.target}")

        if action.action == "follow":
            return client.put(f"/user/following/{action.target}")

        if action.action == "unfollow":
            return client.delete(f"/user/following/{action.target}")

        if action.action == "pin":
            return _pin_repo(client, username, action.target)

        if action.action == "unpin":
            return _unpin_repo(client, username, action.target)

    except Exception:
        logger.exception("Failed to execute %s on %s", action.action, action.target)
        return False

    logger.warning("Unknown action type: %s", action.action)
    return False


def _get_repo_node_id(client: GitHubClient, owner: str, name: str) -> str | None:
    """Look up the GraphQL node ID for a repository."""
    try:
        data = client.graphql(_REPO_ID_QUERY, variables={"owner": owner, "name": name})
        repo_data = data.get("data", {}).get("repository")
        if repo_data:
            return str(repo_data["id"])
    except Exception:
        logger.exception("Failed to look up repo ID for %s/%s", owner, name)
    return None


def _pin_repo(client: GitHubClient, owner: str, repo_name: str) -> bool:
    """Pin a repository using the GraphQL API."""
    node_id = _get_repo_node_id(client, owner, repo_name)
    if not node_id:
        return False
    try:
        client.graphql(_PIN_MUTATION, variables={"itemId": node_id})
        return True
    except Exception:
        logger.exception("Failed to pin %s", repo_name)
        return False


def _unpin_repo(client: GitHubClient, owner: str, repo_name: str) -> bool:
    """Unpin a repository using the GraphQL API."""
    node_id = _get_repo_node_id(client, owner, repo_name)
    if not node_id:
        return False
    try:
        client.graphql(_UNPIN_MUTATION, variables={"itemId": node_id})
        return True
    except Exception:
        logger.exception("Failed to unpin %s", repo_name)
        return False
