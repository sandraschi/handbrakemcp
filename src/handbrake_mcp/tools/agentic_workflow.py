import logging
from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field

from handbrake_mcp import INSTRUCTIONS

logger = logging.getLogger(__name__)


def set_mcp_instance(mcp: FastMCP):
    """Register agentic workflow tool with the provided mcp instance."""

    @mcp.tool()
    async def handbrake_agentic_workflow(
        goal: Annotated[
            str,
            Field(
                description="High-level objective, e.g. 'Optimize all videos in C:/Movies for iPad Pro'",
                min_length=1,
                max_length=1000,
            ),
        ],
        ctx: Context,
    ) -> str:
        """
        High-level agentic workflow to achieve complex transcoding goals.
        Uses SEP-1577 sampling to request guidance from the host.

        ## Return Format
        Markdown `str`: `### Agentic Plan for: <goal>` plus the sampled plan and next-step tools.

        ## Examples
        `handbrake_agentic_workflow("Transcode /watch to AV1")` → step-by-step plan.

        Args:
            goal: The high-level objective (e.g. 'Optimize all videos in C:/Movies for iPad Pro').
            ctx: FastMCP Context for sampling and logging.
        """
        logger.info(f"[WORKFLOW] Starting agentic workflow for goal: {goal}")
        await ctx.info(f"Analyzing goal: {goal}")

        # Request a plan from the host via sampling
        prompt = (
            f"The user goal is: '{goal}'. Suggest a step-by-step plan using only these tools:\n{INSTRUCTIONS}\n"
            f"Specify presets, parameters and target paths where they apply."
        )
        plan_text = (await ctx.sample(prompt, max_tokens=1024)).text
        if not plan_text:
            return "Failed to generate an agentic plan via sampling."

        return (
            f"### Agentic Plan for: {goal}\n\n{plan_text}\n\n"
            "*This is a plan only; nothing has run. Carry it out with the tools it names.*"
        )

    @mcp.tool()
    async def handbrake_optimize_library(
        source_dir: Annotated[str, Field(description="Directory tree to optimize", min_length=1, max_length=1000)],
        target_device: Annotated[
            str, Field(description="Target device profile, e.g. 'iPad Pro'", min_length=1, max_length=100)
        ],
        ctx: Context,
    ) -> str:
        """
        Expert tool to optimize an entire directory for a specific device.
        Leverages sampling to find the best preset for the given device.

        ## Return Format
        Markdown `str` with the device strategy and sampled preset guidance.

        ## Examples
        `handbrake_optimize_library("D:/Videos", "Apple TV 4K")` → optimization strategy.
        """
        await ctx.info(f"Finding optimal preset for {target_device}...")

        prompt = f"What is the best HandBrake preset and CRF for {target_device} in 2026?"
        guidance_text = (await ctx.sample(prompt)).text or "The client returned no guidance."

        return f"Optimization strategy for {target_device} in {source_dir}:\n\n{guidance_text}"
