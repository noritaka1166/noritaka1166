import os
import sys
import time
import requests
from collections import defaultdict

# 設定
GITHUB_TOKEN = os.getenv("GH_TOKEN")
USERNAME = "noritaka1166"
README_PATH = "README.md"
MARKER_START = "<!-- CONTRIBUTIONS:START -->"
MARKER_END = "<!-- CONTRIBUTIONS:END -->"

SEARCH_QUERY = f"is:pr is:merged is:public author:{USERNAME}"
MAX_ATTEMPTS = 4


def fetch_search_page(query, variables):
    # Only retry this read-only GraphQL query, never mutations.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        delay = 2 ** attempt
        try:
            response = requests.post(
                "https://api.github.com/graphql",
                json={"query": query, "variables": variables},
                headers={"Authorization": f"bearer {GITHUB_TOKEN}"},
                timeout=(10, 30),
            )
        except requests.exceptions.SSLError:
            raise
        except (requests.Timeout, requests.ConnectionError) as exc:
            if attempt == MAX_ATTEMPTS:
                raise
            reason = type(exc).__name__
        else:
            status = response.status_code
            retry_after = response.headers.get("Retry-After")
            exhausted = response.headers.get("X-RateLimit-Remaining") == "0"
            limited = status == 429 or (status == 403 and (retry_after or exhausted))
            if status == 200:
                data = response.json()
                limited = any(error.get("type") == "RATE_LIMITED"
                              for error in data.get("errors", []))
                if not limited:
                    return data
            elif not limited and status not in (500, 502, 503, 504):
                response.raise_for_status()
                return response.json()
            if attempt == MAX_ATTEMPTS:
                response.raise_for_status()
                raise RuntimeError("GitHub GraphQL API のレート制限が解除されませんでした")
            reason = "レート制限" if limited else f"HTTP {status}"
            if retry_after is not None:
                delay = max(delay, int(retry_after))
            elif limited:
                reset = response.headers.get("X-RateLimit-Reset")
                delay = max(delay, int(reset) - int(time.time()) + 1) if reset and exhausted else 60
            if delay > 60:
                raise RuntimeError("GitHub API の待機時間が60秒を超えるため更新を中止します")
        print(f"{reason}: {delay}秒後に再試行 ({attempt + 1}/{MAX_ATTEMPTS})", file=sys.stderr)
        time.sleep(delay)


def fetch_all_contributed_repos_via_search():
    repos = set()
    has_next_page = True
    after = None

    while has_next_page:
        query = """
        query ($query: String!, $after: String) {
          search(query: $query, type: ISSUE, first: 100, after: $after) {
            pageInfo {
              endCursor
              hasNextPage
            }
            nodes {
              ... on PullRequest {
                repository {
                  visibility
                  nameWithOwner
                  owner {
                    login
                  }
                }
              }
            }
          }
        }
        """

        variables = {
            "query": SEARCH_QUERY,
            "after": after
        }

        data = fetch_search_page(query, variables)

        if "errors" in data:
            raise Exception(data["errors"])

        for pr in data["data"]["search"]["nodes"]:
            repo = pr["repository"]
            if not repo or repo.get("visibility") != "PUBLIC":
                continue
            owner_login = repo["owner"]["login"]
            full_name = repo["nameWithOwner"]

            if owner_login != USERNAME:
                repos.add(full_name)

        page_info = data["data"]["search"]["pageInfo"]
        after = page_info["endCursor"]
        has_next_page = page_info["hasNextPage"]

    return sorted(repos)

def update_readme(repos):
    grouped = defaultdict(list)
    for full_name in repos:
        owner, name = full_name.split("/")
        grouped[owner].append(name)

    new_lines = [MARKER_START]
    for owner in sorted(grouped):
        new_lines.append(f"- **{owner}**")
        for name in sorted(grouped[owner]):
            pr_url = f"https://github.com/{owner}/{name}/pulls?q=is%3Apr+author%3A{USERNAME}"
            new_lines.append(f"  - [{name}]({pr_url})")
    new_lines.append(MARKER_END)
    new_section = "\n".join(new_lines)

    with open(README_PATH, "r", encoding="utf-8") as f:
        content = f.read()

    if MARKER_START in content and MARKER_END in content:
        before = content.split(MARKER_START)[0]
        after = content.split(MARKER_END)[1]
        updated = before + new_section + after
    else:
        updated = content + "\n" + new_section + "\n"

    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(updated)

if __name__ == "__main__":
    if not GITHUB_TOKEN:
        raise EnvironmentError("GH_TOKEN is not set in environment variables")
    repos = fetch_all_contributed_repos_via_search()
    if not repos:
        raise RuntimeError("No public contributions found. Refusing to overwrite README.md.")
    update_readme(repos)
