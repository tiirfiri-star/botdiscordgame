import asyncio
import json
import os
import random
from typing import Dict, List

import discord
from discord.ext import commands

from games_manager import ALL_GAMES, GROUP_GAMES, SOLO_GAMES, GamesManager

CONFIG_FILE = "config.json"
PREFIX = "-"


def load_config() -> dict:
    default = {
        "group_roles": [],
        "solo_roles": [],
        "announce_channel_id": None,
        "mention_here": False,
        "group_enabled": True,
        "solo_enabled": True,
        "disabled_games": [],
        "points": {},
    }
    if not os.path.exists(CONFIG_FILE):
        save_config(default)
        return default
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for k, v in default.items():
        data.setdefault(k, v)
    return data


def save_config(data: dict) -> None:
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


config = load_config()
games_manager = GamesManager()

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents, help_command=None)


def add_points(user_id: int, amount: int) -> int:
    key = str(user_id)
    config["points"][key] = config["points"].get(key, 0) + amount
    save_config(config)
    return config["points"][key]


def can_control_games(member: discord.Member, game_type: str) -> bool:
    if member.guild_permissions.administrator:
        return True
    role_ids = {r.id for r in member.roles}
    if game_type == "group":
        return bool(role_ids.intersection(set(config["group_roles"])))
    return bool(role_ids.intersection(set(config["solo_roles"])))


def is_game_allowed(game_key: str) -> tuple[bool, str]:
    if game_key in config["disabled_games"]:
        return False, "هذه اللعبة معطلة حالياً من لوحة التحكم."
    if game_key in GROUP_GAMES and not config["group_enabled"]:
        return False, "الألعاب الجماعية متوقفة حالياً من لوحة التحكم."
    if game_key in SOLO_GAMES and not config["solo_enabled"]:
        return False, "الألعاب الفردية متوقفة حالياً من لوحة التحكم."
    return True, ""


async def announce_game(guild: discord.Guild, title: str, description: str):
    channel_id = config.get("announce_channel_id")
    if not channel_id:
        return
    channel = guild.get_channel(channel_id)
    if not isinstance(channel, discord.TextChannel):
        return
    content = "@here " if config.get("mention_here") else ""
    embed = discord.Embed(title=title, description=description, color=discord.Color.blurple())
    await channel.send(content=content or None, embed=embed)


class GroupRolesSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(
            placeholder="اختر رولات التحكم بالألعاب الجماعية...",
            min_values=0,
            max_values=10,
        )

    async def callback(self, interaction: discord.Interaction):
        config["group_roles"] = [r.id for r in self.values]
        save_config(config)
        await interaction.response.send_message("تم تحديث رولات الألعاب الجماعية.", ephemeral=True)


class SoloRolesSelect(discord.ui.RoleSelect):
    def __init__(self):
        super().__init__(
            placeholder="اختر رولات التحكم بالألعاب الفردية...",
            min_values=0,
            max_values=10,
        )

    async def callback(self, interaction: discord.Interaction):
        config["solo_roles"] = [r.id for r in self.values]
        save_config(config)
        await interaction.response.send_message("تم تحديث رولات الألعاب الفردية.", ephemeral=True)


class AnnounceChannelSelect(discord.ui.ChannelSelect):
    def __init__(self):
        super().__init__(
            placeholder="اختر روم إعلانات الألعاب...",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction):
        config["announce_channel_id"] = self.values[0].id
        save_config(config)
        await interaction.response.send_message(
            f"تم تحديد روم الإعلانات: {self.values[0].mention}", ephemeral=True
        )


class DisableGamesSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label=name,
                value=key,
                default=key in config["disabled_games"],
            )
            for key, name in ALL_GAMES.items()
        ]
        super().__init__(
            placeholder="اختر الألعاب المراد تعطيلها (أو اتركها مفعلة)...",
            min_values=0,
            max_values=len(options),
            options=options,
        )

    async def callback(self, interaction: discord.Interaction):
        config["disabled_games"] = list(self.values)
        save_config(config)
        await interaction.response.send_message("تم تحديث قائمة الألعاب المعطلة.", ephemeral=True)


class ControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(GroupRolesSelect())
        self.add_item(SoloRolesSelect())
        self.add_item(AnnounceChannelSelect())
        self.add_item(DisableGamesSelect())

    @discord.ui.button(label="تبديل @here", style=discord.ButtonStyle.primary, row=4)
    async def toggle_here(self, interaction: discord.Interaction, button: discord.ui.Button):
        config["mention_here"] = not config["mention_here"]
        save_config(config)
        state = "مفعل" if config["mention_here"] else "غير مفعل"
        await interaction.response.send_message(f"منشن @here أصبح: **{state}**", ephemeral=True)

    @discord.ui.button(label="تبديل الجماعية", style=discord.ButtonStyle.secondary, row=4)
    async def toggle_group(self, interaction: discord.Interaction, button: discord.ui.Button):
        config["group_enabled"] = not config["group_enabled"]
        save_config(config)
        state = "مفعلة" if config["group_enabled"] else "متوقفة"
        await interaction.response.send_message(f"الألعاب الجماعية أصبحت: **{state}**", ephemeral=True)

    @discord.ui.button(label="تبديل الفردية", style=discord.ButtonStyle.secondary, row=4)
    async def toggle_solo(self, interaction: discord.Interaction, button: discord.ui.Button):
        config["solo_enabled"] = not config["solo_enabled"]
        save_config(config)
        state = "مفعلة" if config["solo_enabled"] else "متوقفة"
        await interaction.response.send_message(f"الألعاب الفردية أصبحت: **{state}**", ephemeral=True)


class LobbyView(discord.ui.View):
    def __init__(self, channel_id: int, game_key: str):
        super().__init__(timeout=180)
        self.channel_id = channel_id
        self.game_key = game_key

    @discord.ui.button(label="دخول اللعبة", style=discord.ButtonStyle.success)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        session = games_manager.active_sessions.get(self.channel_id)
        if not session or not session.active:
            return await interaction.response.send_message("انتهت هذه الجلسة.", ephemeral=True)
        added = session.add_player(interaction.user.id)
        msg = "تم انضمامك للعبة!" if added else "أنت منضم بالفعل."
        await interaction.response.send_message(msg, ephemeral=True)

    @discord.ui.button(label="بدء الجولة", style=discord.ButtonStyle.primary)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        session = games_manager.active_sessions.get(self.channel_id)
        if not session or not session.active:
            return await interaction.response.send_message("لا توجد جلسة نشطة.", ephemeral=True)
        if interaction.user.id != session.host_id and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("فقط منشئ اللعبة أو الأدمن يمكنه البدء.", ephemeral=True)

        if self.game_key == "roulette":
            loser_id = games_manager.pick_roulette_loser(session)
            add_points(interaction.user.id, 1)
            games_manager.end_session(self.channel_id)
            await interaction.response.send_message(f"🎡 الروليت دار ووقع على <@{loser_id}>!")
        elif self.game_key == "bomb":
            await interaction.response.send_message("💣 القنبلة اشتعلت! العد التنازلي 10 ثواني...")
            victim_id = await games_manager.countdown_bomb(interaction.channel, session, seconds=10)
            if victim_id:
                await interaction.channel.send(f"💥 انفجرت القنبلة في <@{victim_id}>!")
        elif self.game_key == "hide":
            res = games_manager.hide_result(session)
            caught_txt = "، ".join(f"<@{u}>" for u in res["caught"]) or "لا أحد"
            escaped_txt = "، ".join(f"<@{u}>" for u in res["escaped"]) or "لا أحد"
            for u in res["escaped"]:
                add_points(u, 2)
            games_manager.end_session(self.channel_id)
            await interaction.response.send_message(
                f"🙈 الباحث: <@{res['seeker']}>\n✅ الهاربون (+2 نقاط): {escaped_txt}\n❌ الممسوكون: {caught_txt}"
            )
        elif self.game_key == "mafia":
            roles = games_manager.assign_mafia_roles(session)
            for pid, role in roles.items():
                user = interaction.guild.get_member(pid)
                if user:
                    try:
                        await user.send(f"🎭 دورك في المافيا: **{role}**")
                    except discord.Forbidden:
                        pass
            await interaction.response.send_message("🕵️ تم توزيع أدوار المافيا في الخاص!")
        elif self.game_key == "chairs":
            eliminated = games_manager.chairs_round(session)
            if eliminated:
                await interaction.response.send_message(f"🪑 خرج من الجولة: <@{eliminated}>. المتبقون: {len(session.players)}")
            else:
                winner = session.players[0] if session.players else None
                add_points(winner, 3) if winner else None
                games_manager.end_session(self.channel_id)
                await interaction.response.send_message(f"🏆 الفائز بالكراسي الموسيقية (+3 نقاط): <@{winner}>!")


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} ({bot.user.id})")


@bot.command(name="تحكم")
@commands.has_permissions(administrator=True)
async def control_panel(ctx: commands.Context):
    disabled_names = [ALL_GAMES[k] for k in config["disabled_games"] if k in ALL_GAMES]
    embed = discord.Embed(title="🎛️ لوحة تحكم بوت الألعاب", color=discord.Color.gold())
    embed.add_field(name="منشن @here", value="مفعل" if config["mention_here"] else "غير مفعل", inline=True)
    embed.add_field(name="الألعاب الجماعية", value="مفعلة" if config["group_enabled"] else "متوقفة", inline=True)
    embed.add_field(name="الألعاب الفردية", value="مفعلة" if config["solo_enabled"] else "متوقفة", inline=True)
    embed.add_field(
        name="الألعاب المعطلة",
        value="، ".join(disabled_names) if disabled_names else "لا يوجد",
        inline=False,
    )
    await ctx.send(embed=embed, view=ControlPanelView())


async def start_group_game(ctx: commands.Context, game_key: str):
    if not can_control_games(ctx.author, "group"):
        return await ctx.reply("ليس لديك صلاحية تشغيل الألعاب الجماعية.")
    allowed, reason = is_game_allowed(game_key)
    if not allowed:
        return await ctx.reply(reason)
    if games_manager.has_session(ctx.channel.id):
        return await ctx.reply("توجد لعبة نشطة بالفعل في هذا الروم.")

    games_manager.start_session(ctx.channel.id, game_key, ctx.author.id)
    game_name = ALL_GAMES[game_key]
    view = LobbyView(ctx.channel.id, game_key)
    await ctx.send(f"🎮 بدأت لعبة **{game_name}**! اضغط **دخول اللعبة** ثم **بدء الجولة**.", view=view)
    await announce_game(ctx.guild, f"بدأت لعبة {game_name}", f"في الروم {ctx.channel.mention} بواسطة {ctx.author.mention}")


@bot.command(name="روليت")
async def cmd_roulette(ctx: commands.Context):
    await start_group_game(ctx, "roulette")


@bot.command(name="بومب")
async def cmd_bomb(ctx: commands.Context):
    await start_group_game(ctx, "bomb")


@bot.command(name="هايد")
async def cmd_hide(ctx: commands.Context):
    await start_group_game(ctx, "hide")


@bot.command(name="مافيا")
async def cmd_mafia(ctx: commands.Context):
    await start_group_game(ctx, "mafia")


@bot.command(name="كراسي")
async def cmd_chairs(ctx: commands.Context):
    await start_group_game(ctx, "chairs")


@bot.command(name="انهاء")
async def cmd_stop_game(ctx: commands.Context):
    if not can_control_games(ctx.author, "group"):
        return await ctx.reply("ليس لديك صلاحية إيقاف الألعاب.")
    session = games_manager.end_session(ctx.channel.id)
    if not session:
        return await ctx.reply("لا توجد لعبة نشطة في هذا الروم.")
    await ctx.send("🛑 تم إيقاف اللعبة.")


@bot.command(name="حجرة")
async def cmd_rps(ctx: commands.Context, choice: str = ""):
    if not can_control_games(ctx.author, "solo"):
        return await ctx.reply("ليس لديك صلاحية تشغيل الألعاب الفردية.")
    allowed, reason = is_game_allowed("rps")
    if not allowed:
        return await ctx.reply(reason)
    options = ["حجرة", "ورقة", "مقص"]
    if choice not in options:
        return await ctx.reply("اكتب: `-حجرة حجرة` أو `ورقة` أو `مقص`.")
    bot_choice = random.choice(options)
    wins = {("حجرة", "مقص"), ("ورقة", "حجرة"), ("مقص", "ورقة")}
    if choice == bot_choice:
        result = "تعادل!"
    elif (choice, bot_choice) in wins:
        pts = add_points(ctx.author.id, 1)
        result = f"فزت! (+1 نقطة، مجموعك: {pts})"
    else:
        result = "خسرت!"
    await ctx.reply(f"اختيارك: **{choice}** | اختياري: **{bot_choice}** → {result}")


@bot.command(name="تخمين")
async def cmd_guess(ctx: commands.Context, number: int = 0):
    if not can_control_games(ctx.author, "solo"):
        return await ctx.reply("ليس لديك صلاحية تشغيل الألعاب الفردية.")
    allowed, reason = is_game_allowed("guess")
    if not allowed:
        return await ctx.reply(reason)
    target = random.randint(1, 5)
    if number == target:
        pts = add_points(ctx.author.id, 2)
        await ctx.reply(f"🎯 صحيح! الرقم كان **{target}** (+2 نقاط، مجموعك: {pts})")
    else:
        await ctx.reply(f"❌ خطأ، الرقم كان **{target}**.")


@bot.command(name="نرد")
async def cmd_dice(ctx: commands.Context):
    if not can_control_games(ctx.author, "solo"):
        return await ctx.reply("ليس لديك صلاحية تشغيل الألعاب الفردية.")
    allowed, reason = is_game_allowed("dice")
    if not allowed:
        return await ctx.reply(reason)
    roll = random.randint(1, 6)
    await ctx.reply(f"🎲 نتيجة النرد: **{roll}**")


@bot.command(name="نقاط")
async def cmd_points(ctx: commands.Context, member: discord.Member = None):
    target = member or ctx.author
    pts = config["points"].get(str(target.id), 0)
    await ctx.reply(f"🏅 نقاط {target.mention}: **{pts}**")


@bot.command(name="توب")
async def cmd_top(ctx: commands.Context):
    sorted_pts = sorted(config["points"].items(), key=lambda x: x[1], reverse=True)[:10]
    if not sorted_pts:
        return await ctx.reply("لا توجد نقاط مسجلة بعد.")
    lines = [f"**{i+1}.** <@{uid}> — `{pts}` نقطة" for i, (uid, pts) in enumerate(sorted_pts)]
    embed = discord.Embed(title="🏆 توب النقاط", description="\n".join(lines), color=discord.Color.green())
    await ctx.send(embed=embed)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN") or "PUT_YOUR_BOT_TOKEN_HERE"
    bot.run(token)