import asyncio
import os
import sys
import tempfile
from collections import deque
import discord
from discord import app_commands
from discord.ext import commands
import imageio_ffmpeg
import yt_dlp

# pip ile kurulan deno gibi araçların Render ortamında bulunabilmesi için PATH'e ekle
BIN_DIR = os.path.dirname(sys.executable)
if BIN_DIR not in os.environ.get("PATH", ""):
    os.environ["PATH"] = f"{BIN_DIR}:{os.environ.get('PATH', '')}"

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()


def get_cookie_file() -> str | None:
    """Sunucu ortam değişkenindeki YOUTUBE_COOKIES metnini geçici dosyaya yazar."""
    cookie_data = os.getenv("YOUTUBE_COOKIES")
    if not cookie_data or not cookie_data.strip():
        return None
    cookie_path = os.path.join(tempfile.gettempdir(), "yt_cookies.txt")
    with open(cookie_path, "w", encoding="utf-8") as f:
        f.write(cookie_data.strip() + "\n")
    return cookie_path


def build_ytdl() -> yt_dlp.YoutubeDL:
    options = {
        "format": "bestaudio[ext=webm]/bestaudio[ext=m4a]/bestaudio/best",
        "default_search": "ytsearch1",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "source_address": "0.0.0.0",
    }
    cookie_file = get_cookie_file()
    if cookie_file:
        options["cookiefile"] = cookie_file
    return yt_dlp.YoutubeDL(options)


ytdl = build_ytdl()


def build_ffmpeg_options(track: dict) -> dict:
    """YouTube'un 403 vermemesi için yt-dlp başlıklarını FFmpeg'e aktarır."""
    stream_url = track["stream_url"]
    headers = track.get("http_headers") or {}

    before_parts = []
    if ".m3u8" not in stream_url:
        before_parts.append("-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5")

    user_agent = headers.get("User-Agent")
    if user_agent:
        safe_ua = user_agent.replace('"', "")
        before_parts.append(f'-user_agent "{safe_ua}"')

    header_lines = []
    for key in ("Cookie", "Referer", "Origin"):
        val = headers.get(key)
        if val:
            header_lines.append(f"{key}: {val}")
    if header_lines:
        raw_headers = "\\r\\n".join(header_lines) + "\\r\\n"
        before_parts.append(f'-headers "{raw_headers}"')

    opts = {
        "executable": FFMPEG_EXE,
        "options": "-vn -b:a 192k",
    }
    if before_parts:
        opts["before_options"] = " ".join(before_parts)
    return opts


def fetch_track_sync(query: str) -> dict | None:
    clean_query = query.strip()
    is_url = clean_query.startswith(("http://", "https://"))
    search_query = clean_query if is_url else f"ytsearch1:{clean_query}"

    info = ytdl.extract_info(search_query, download=False)
    if not info:
        return None
    if "entries" in info:
        entries = [e for e in info["entries"] if e]
        if not entries:
            return None
        info = entries[0]

    return {
        "stream_url": info["url"],
        "http_headers": info.get("http_headers") or {},
        "title": info.get("title", "Bilinmeyen Parça"),
        "webpage_url": info.get("webpage_url", clean_query),
        "query": info.get("webpage_url", search_query),
    }


class GuildMusicState:
    def __init__(self, bot: commands.Bot, guild: discord.Guild):
        self.bot = bot
        self.guild = guild
        self.queue: deque[dict] = deque()
        self.current: dict | None = None
        self.loop_mode: str = "off"  # "off" | "single" | "queue"
        self.prefetch_task: asyncio.Task | None = None

    async def resolve_track(self, track: dict) -> dict | None:
        if track.get("stream_url"):
            return track
        loop = asyncio.get_running_loop()
        fresh = await loop.run_in_executor(None, fetch_track_sync, track["query"])
        if fresh:
            track.update(fresh)
        return track

    def schedule_prefetch(self):
        if self.prefetch_task and not self.prefetch_task.done():
            self.prefetch_task.cancel()
        if self.queue and not self.queue[0].get("stream_url"):
            self.prefetch_task = asyncio.create_task(self.resolve_track(self.queue[0]))

    async def play_next(self):
        vc = self.guild.voice_client
        if not vc or not vc.is_connected():
            self.queue.clear()
            self.current = None
            return

        if self.loop_mode == "single" and self.current:
            next_track = self.current
        else:
            if self.loop_mode == "queue" and self.current:
                self.queue.append({
                    "title": self.current["title"],
                    "webpage_url": self.current["webpage_url"],
                    "query": self.current["query"],
                    "requester": self.current.get("requester", "Bilinmiyor"),
                    "stream_url": None,
                    "http_headers": {},
                })
            if not self.queue:
                self.current = None
                return
            next_track = self.queue.popleft()

        resolved = await self.resolve_track(next_track)
        if not resolved:
            await self.play_next()
            return

        self.current = resolved

        def after_playback(error: Exception | None):
            if error:
                print(f"[{self.guild.name}] Ses hatası: {error}")
            asyncio.run_coroutine_threadsafe(self.play_next(), self.bot.loop)

        ffmpeg_opts = build_ffmpeg_options(resolved)
        source = discord.FFmpegPCMAudio(resolved["stream_url"], **ffmpeg_opts)
        vc.play(source, after=after_playback)
        self.schedule_prefetch()


class MusicCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.states: dict[int, GuildMusicState] = {}

    def get_state(self, guild: discord.Guild) -> GuildMusicState:
        if guild.id not in self.states:
            self.states[guild.id] = GuildMusicState(self.bot, guild)
        return self.states[guild.id]

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return
        vc = member.guild.voice_client
        if vc and vc.channel and len([m for m in vc.channel.members if not m.bot]) == 0:
            state = self.get_state(member.guild)
            state.queue.clear()
            state.current = None
            await vc.disconnect()

    @app_commands.command(name="pub", description="Sese katılır ve YouTube linki veya şarkı adıyla reklamsız müzik çalar.")
    @app_commands.describe(sarki="YouTube linki veya şarkı adı")
    async def pub(self, interaction: discord.Interaction, sarki: str):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message("Önce bir ses kanalına katılmalısın.", ephemeral=True)
            return

        await interaction.response.defer(thinking=True)
        target_channel = interaction.user.voice.channel
        vc = interaction.guild.voice_client
        loop = asyncio.get_running_loop()

        # Botu anında sese sokarken eşzamanlı olarak şarkıyı YouTube'dan bul
        async def ensure_voice():
            nonlocal vc
            if vc is None:
                vc = await target_channel.connect(self_deaf=True)
            elif vc.channel != target_channel:
                await vc.move_to(target_channel)

        try:
            _, track = await asyncio.gather(
                ensure_voice(),
                loop.run_in_executor(None, fetch_track_sync, sarki),
            )
        except Exception as e:
            await interaction.followup.send(f"Şarkı alınırken hata oluştu: `{e}`")
            return

        if not track:
            await interaction.followup.send("YouTube'da aramana uygun sonuç bulunamadı.")
            return

        state = self.get_state(interaction.guild)
        track["requester"] = interaction.user.mention
        state.queue.append(track)

        if not vc.is_playing() and not vc.is_paused():
            await state.play_next()
            await interaction.followup.send(
                f"{interaction.user.mention} bu müziği çaldı: **[{track['title']}]({track['webpage_url']})**"
            )
        else:
            state.schedule_prefetch()
            await interaction.followup.send(
                f"{interaction.user.mention} sıraya ekledi (#{len(state.queue)}): **[{track['title']}]({track['webpage_url']})**"
            )

    @app_commands.command(name="dongu", description="Döngü modunu değiştirir (Kapalı / Tek Şarkı / Tüm Sıra).")
    async def dongu(self, interaction: discord.Interaction):
        state = self.get_state(interaction.guild)
        modes = {"off": "single", "single": "queue", "queue": "off"}
        labels = {
            "off": "Döngü: **Kapalı**",
            "single": "Döngü: **Tek Şarkı**",
            "queue": "Döngü: **Tüm Sıra**",
        }
        state.loop_mode = modes[state.loop_mode]
        await interaction.response.send_message(labels[state.loop_mode])

    @app_commands.command(name="gec", description="Çalan şarkıyı anında geçer.")
    async def gec(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if not vc or not vc.is_playing():
            await interaction.response.send_message("Şu anda çalan bir şarkı yok.", ephemeral=True)
            return
        state = self.get_state(interaction.guild)
        if state.loop_mode == "single":
            state.loop_mode = "off"
        vc.stop()
        await interaction.response.send_message(f"{interaction.user.mention} şarkıyı geçti.")

    @app_commands.command(name="dur", description="Müziği durdurur ve botu sesten çıkarır.")
    async def dur(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        if vc and vc.is_connected():
            state = self.get_state(interaction.guild)
            state.queue.clear()
            state.current = None
            state.loop_mode = "off"
            await vc.disconnect()
            await interaction.response.send_message(f"{interaction.user.mention} müziği durdurdu.")
        else:
            await interaction.response.send_message("Şu anda bir ses kanalında değilim.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(MusicCog(bot))
