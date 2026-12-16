"""
cogs/main_group.py — /setgrouprankmain command (Server Owner only)
"""
import datetime
import discord
from discord import app_commands
from discord.ext import commands

from utils.roblox_group import MAIN_GROUP_ID, set_group_rank_by_number

MAIN_GROUP_ROLES = [
    app_commands.Choice(name="Opened Eye (254)", value=254),
    app_commands.Choice(name="Game Access (220)", value=220),
    app_commands.Choice(name="Developer (200)", value=200),
    app_commands.Choice(name="Community Manager (100)", value=100),
    app_commands.Choice(name="Admin (60)", value=60),
    app_commands.Choice(name="Staff (50)", value=50),
    app_commands.Choice(name="Tester (40)", value=40),
    app_commands.Choice(name="Contributor (4)", value=4),
    app_commands.Choice(name="Member (1)", value=1),
]


class MainGroupCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="setgrouprankmain",
        description="Set a user's rank in the main Afternight Legacies Roblox group (Server Owner only).",
    )
    @app_commands.guild_only()
    @app_commands.describe(
        roblox_user="Roblox username OR numeric Roblox user ID",
        role="The Afternight Legacies group role to assign",
    )
    @app_commands.choices(role=MAIN_GROUP_ROLES)
    async def setgrouprankmain(
        self,
        interaction: discord.Interaction,
        roblox_user: str,
        role: app_commands.Choice[int],
    ):
        # Strict Discord Server Owner check
        if not interaction.guild or interaction.user.id != interaction.guild.owner_id:
            return await interaction.response.send_message(
                "❌ Only the **Server Owner** can use `/setgrouprankmain`.",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)

        success, message = await set_group_rank_by_number(
            roblox_identifier=roblox_user,
            target_rank=role.value,
            group_id=MAIN_GROUP_ID,
        )

        if not success:
            return await interaction.followup.send(f"❌ {message}", ephemeral=True)

        embed = discord.Embed(
            title="👑 Main Group Rank Updated",
            description=message,
            color=discord.Color.gold(),
            timestamp=datetime.datetime.now(datetime.timezone.utc),
        )
        embed.add_field(name="Group", value=f"Afternight Legacies (`{MAIN_GROUP_ID}`)", inline=True)
        embed.add_field(name="Assigned Role", value=role.name, inline=True)
        embed.set_footer(text=f"Executed by {interaction.user.display_name}")
        await interaction.followup.send(embed=embed, ephemeral=True)

        # Log to bot action channel if available
        if hasattr(self.bot, "log_action"):
            log_embed = discord.Embed(
                title="📋 Main Roblox Group Rank Changed",
                color=discord.Color.gold(),
                timestamp=datetime.datetime.now(datetime.timezone.utc),
            )
            log_embed.add_field(name="Target", value=f"`{roblox_user}`", inline=True)
            log_embed.add_field(name="New Role", value=role.name, inline=True)
            log_embed.add_field(name="By", value=interaction.user.mention, inline=True)
            await self.bot.log_action(log_embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(MainGroupCog(bot))
