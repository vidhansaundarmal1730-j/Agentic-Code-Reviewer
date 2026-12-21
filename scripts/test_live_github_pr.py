import asyncio

from app.github.client import GitHubAPIError, GitHubClient

OWNER = "vidhansaundarmal1730-j"
REPO = "Developer-Productivity-MCP-Server"
PR_NUMBER = 1


async def main():
    try:
        async with GitHubClient() as github:
            print("\n--- REPOSITORY ---")
            repository = await github.get_repository(OWNER, REPO)
            print("Name:", repository["full_name"])
            print("Private:", repository["private"])

            print("\n--- PULL REQUEST ---")
            pr = await github.get_pull_request(OWNER, REPO, PR_NUMBER)
            print("Number:", pr["number"])
            print("Title:", pr["title"])
            print("State:", pr["state"])
            print("Base:", pr["base"]["ref"])
            print("Head:", pr["head"]["ref"])

            print("\n--- CHANGED FILES ---")
            files = await github.list_pull_request_files(
                OWNER, REPO, PR_NUMBER
            )
            print("Total changed files:", len(files))

            for file in files:
                print("\nFile:", file["filename"])
                print("Status:", file["status"])
                print("Additions:", file["additions"])
                print("Deletions:", file["deletions"])
                print("Patch:")
                print(file.get("patch", "Patch unavailable"))

    except GitHubAPIError as exc:
        print("GitHub API error:", exc)
    except Exception as exc:
        print("Unexpected error:", type(exc).__name__, str(exc))


if __name__ == "__main__":
    asyncio.run(main())
