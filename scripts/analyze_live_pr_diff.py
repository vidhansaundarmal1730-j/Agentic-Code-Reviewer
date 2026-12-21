import asyncio

from app.analysis.diff_parser import parse_diff
from app.github.client import GitHubClient

OWNER = "vidhansaundarmal1730-j"
REPO = "Developer-Productivity-MCP-Server"
PR_NUMBER = 1


async def main():
    async with GitHubClient() as github:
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

        print(f"\nAnalyzing PR #{pr['number']}: {pr['title']}")
        print(f"Total changed files: {len(files)}")

        for file in files:
            print(f"\n{'=' * 60}")
            print("File:", file["filename"])
            print("Status:", file["status"])

            patch = file.get("patch")

            if not patch:
                print("No patch available.")
                continue

            parsed_lines = parse_diff(patch)

            added = [
                line for line in parsed_lines
                if line.line_type == "added"
            ]

            removed = [
                line for line in parsed_lines
                if line.line_type == "removed"
            ]

            context = [
                line for line in parsed_lines
                if line.line_type == "context"
            ]

            print("Added lines:", len(added))
            print("Removed lines:", len(removed))
            print("Context lines:", len(context))

            print("\nAdded code:")
            for line in added:
                print(
                    f"  New line {line.new_line_number}: "
                    f"{line.content}"
                )

            print("\nRemoved code:")
            for line in removed:
                print(
                    f"  Old line {line.old_line_number}: "
                    f"{line.content}"
                )


if __name__ == "__main__":
    asyncio.run(main())