import asyncio
import glob
import os
import tempfile
import uuid
from collections import deque
import discord
from discord import app_commands
from discord.ext import commands
import imageio_ffmpeg
import yt_dlp

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
TEMP_DIR = os.path.join(tempfile.gettempdir(), "discord_music")
os.makedirs(TEMP_DIR, exist_ok=True)

YTDL_OPTIONS = {
    "format": "bestaudio/best",
    "default_search": "scsearch1",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "nocheckcertificate": True,
    "outtmpl": os.path.join(TEMP_DIR, "%(id)s_%(ext)s.%(ext)s"),
}


def download_track_sync(query: str) -> dict | None:
    """Şarkıyı SoundCloud'dan (veya verilen direkt linkten) geçici dosyaya indirir."""
    clean_query = query.strip()
    is_url = clean_query.startswith(("http://", "https://"))
    search_query = clean_query if is_url else f"scsearch1:{clean_query}"

    unique_name = uuid.uuid4().hex
    opts = dict(YTDL_OPTIONS)
    opts["outtmpl"] = os.path.join(TEMP_DIR, f"{unique_name}.%(ext)s")

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(search_query, download=True)
        if not info:
            return None
        if "entries" in info:
            entries = [e for e in info["entries"] if e]
            if not entries:
                return None
            info = entries[0]

        # İndirilen gerçek dosya yolunu bul
        matches = glob.glob(os.path.join(TEMP_DIR, f"{unique_name}.*"))
        if not matches:
            return None
        file_path = matches[0]

    return {
        "file_path": file_path,
        "title": info.get("title", "Bilinmeyen Parça"),
        "webpage_url": info.get("webpage_url", clean_query),
        "query": info.get("webpage_url", search_query),
    }


def remove_file(path: str | None):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except Exception:
            pass


class GuildMusicState:
    def __init__(self, bot: commands.Bot, guild: discord.Guild):
        self.bot = bot
        self.guild = guild
        self.queue: deque[dict] = deque()
        self.current: dict | None = None
        self.loop_mode: str = "off"  # "off" | "single" | "queue"

    async def play_next(self):
        vc = self.guild.voice_client
        if not vc or not vc.is_connected():
            self.cleanup_all()
            return

        if self.loop_mode == "single" and self.current and os.path.exists(self.current.get("file_path", "")):
            next_track = self.current
        else:
            if self.current:
                if self.loop_mode == "queue":
                    self.queue.append({
                        "title": self.current["title"],
                        "webpage_url": self.current["webpage_url"],
                        "query": self.current["query"],
                        "requester": self.current.get("requester", "Bilinmiyor"),
                        "file_path": None,
                    })
                else:
                    remove_file(self.current.get("file_path"))

            if not self.queue:
                self.current = None
                return

            next_track = self.queue.popleft()

            # Kuyruk döngüsünden geldiyse dosyayı yeniden indir
            if not next_track.get("file_path") or not os.path.exists(next_track["file_path"]):
                loop = asyncio.get_running_loop()
                fresh = await loop.run_in_executor(None, download_track_sync, next_track["query"])
                if not fresh:
                    await self.play_next()
                    return
                next_track.update(fresh)

        self.current = next_track

        def after_playback(error: Exception | None):
            if error:
                print(f"[{self.guild.name}] Ses hatası: {error}")
            asyncio.run_coroutine_threadsafe(self.play_next(), self.bot.loop)

        source = discord.FFmpegPCMAudio(
            next_track["file_path"],
            executable=FFMPEG_EXE,
            options="-vn -b:a 192k",
        )
        vc.play(source, after=after_playback)

    def cleanup_all(self):
        if self.current:
            remove_file(self.current.get("file_path"))
        while self.queue:
            item = self.queue.popleft()
            remove_file(item.get("file_path"))
        self.current = None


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
            state.cleanup_all()
            await vc.disconnect()

    @app_commands.command(name="pub", description="Sese katılır ve reklamsız müzik çalar (SoundCloud arama).")
    @app_commands.describe(sarki="Şarkı adı veya SoundCloud linki")
    async def pub(self, interaction: discord.Interaction, sarki: str):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message("Önce bir ses kanalına katılmalısın.", ephemeral=True)
            return

        await interaction.response.defer(thinking=True)
        target_channel = interaction.user.voice.channel
        vc = interaction.guild.voice_client
        loop = asyncio.get_running_loop()

        async def ensure_voice():
            nonlocal vc
            if vc is None:
                vc = await target_channel.connect(self_deaf=True)
            elif vc.channel != target_channel:
                await vc.move_to(target_channel)

        try:
            _, track = await asyncio.gather(
                ensure_voice(),
                loop.run_in_executor(None, download_track_sync, sarki),
            )
        except Exception as e:
            await interaction.followup.send(f"Şarkı alınırken hata oluştu: `{e}`")
            return

        if not track:
            await interaction.followup.send("Aramana uygun sonuç bulunamadı.")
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
            state.loop_mode = "off"
            state.cleanup_all()
            await vc.disconnect()
            await interaction.response.send_message(f"{interaction.user.mention} müziği durdurdu.")
        else:
            await interaction.response.send_message("Şu anda bir ses kanalında değilim.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(MusicCog(bot))
