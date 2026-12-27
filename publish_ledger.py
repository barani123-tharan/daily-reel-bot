"""Fail-closed duplicate guard for Instagram media publishing."""
import os, requests
def already_published(host, token, account, marker):
    response = requests.get(f"{host}/{account}/media", params={"fields":"id,caption,permalink","limit":50,"access_token":token},timeout=30)
    response.raise_for_status()
    for item in response.json().get("data",[]):
        if marker in (item.get("caption") or ""):
            return item
    return None
