import asyncio
import json

from app.analysis.context_builder import build_pr_context
from app.github.client import GitHubClient

OWNER = "vidhansaundarmal1730-j"
REPO = "Developer-Productivity-MCP-Server"
PR_NUMBER = 1


async def main():
    async with GitHubClient() as github:
        print("Fetching pull request...")

        pr = await github.get_pull_request(
            OWNER,
            REPO,
            PR_NUMBER,
        )

        files = await github.list_pull_request_files(
            OWNER,
            REPO,
            PR_NUMBER,
        )

        print("Building structured PR context...")

        context = build_pr_context(pr, files)

        print("\n--- STRUCTURED PR CONTEXT ---")

        print(
            json.dumps(
                context,
                indent=4,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    asyncio.run(main())