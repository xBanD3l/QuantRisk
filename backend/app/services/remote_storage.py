from __future__ import annotations

import httpx

from ..auth import bearer_token, supabase_url
from ..schemas import AnalysisResponse


def fetch_saved_analysis(analysis_id: str, authorization: str | None, api_key: str | None) -> AnalysisResponse | None:
    """Load one of the caller's saved analyses from Supabase.

    The caller's own token is forwarded, so row-level security limits the
    result to rows they own. This path never uses a privileged key.
    """
    token = bearer_token(authorization)
    if not token or not api_key:
        return None

    try:
        response = httpx.get(
            f"{supabase_url()}/rest/v1/analyses",
            params={
                "analysis_id": f"eq.{analysis_id}",
                "payload": "not.is.null",
                "select": "payload",
                "limit": "1",
            },
            headers={"apikey": api_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
        response.raise_for_status()
        rows = response.json()
        if not rows:
            return None
        return AnalysisResponse.model_validate({**rows[0]["payload"], "analysis_id": analysis_id})
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
