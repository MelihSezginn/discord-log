import asyncio
import os
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
import discord
from discord import app_commands, ui
from discord.ext import commands, tasks
import wavelink

DEFAULT_THUMB = "https://i.imgur.com/8b2K7jM.png"

PUBLIC_NODES = [
    {
        "identifier": "Vinster-v421",
        "uri": "https://freelavalinkvinster.in:443",
        "password": "youshallnotpass",
    },
    {
        "identifier": "Serenetia-v4",
        "uri": "https://lavalinkv4.serenetia.com:443",
        "password": "https://seretia.link/discord",
    },
]


def clean_query(query: str) -> str:
    """YouTube tek video linkindeki &list= / &start_radio= eklerini temizler."""
    q = query.strip()
    if not q.startswith(("http://", "https://")):
        return q
    parsed = urlparse(q)
    host = parsed.netloc.lower()
    if "youtube.com" in host or "music.youtube.com" in host:
        params = parse_qs(parsed.query)
        if "v" in params:
            clean_qs = urlencode({"v": params["v"][0]})
            return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", clean_qs, ""))
    return q


def format_ms(ms: int) -> str:
    seconds = max(0, ms // 1000)
    mins, secs = divmod(seconds, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def build_progress_bar(position: int, length: int, size: int = 16) -> str:
    if length <= 0:
        return "🔘" + "▬" * (size - 1)
    ratio = min(1.0, max(0.0, position / length))
    index = min(size - 1, int(ratio * size))
    return "▬" * index + "🔘" + "▬" * (size - index - 1)


def loop_label(mode: wavelink.QueueMode) -> str:
    if mode == wavelink.QueueMode.loop:
        return "Tek Şarkı"
    if mode == wavelink.QueueMode.loop_all:
        return "Tüm Sıra"
    return "Kapalı"


class NowPlayingLayout(ui.LayoutView):
    """Kapak fotoğraflı, süre çubuklu ve butonlu modern müzik kartı."""

    def __init__(self, cog: "MusicCog", player: wavelink.Player):
        super().__init__(timeout=None)
        self.cog = cog
        self.player = player
        track = player.current
        meta = cog.get_meta(player.guild.id)

        container = ui.Container(accent_colour=discord.Colour.blurple())

        if track:
            thumb_url = getattr(track, "artwork", None) or DEFAULT_THUMB
            requester = (
                getattr(track, "extras", None)
                and getattr(track.extras, "requester", None)
                or meta.get("requester", "Bilinmiyor")
            )
            pos_str = format_ms(player.position)
            len_str = format_ms(track.length)
            bar = build_progress_bar(player.position, track.length)

            header_section = ui.Section(
                ui.TextDisplay(f"🎵 **ŞİMDİ ÇALIYOR**\n### [{track.title}]({track.uri})\n{track.author}"),
                accessory=ui.Thumbnail(media=thumb_url),
            )
            container.add_item(header_section)
            container.add_item(ui.Separator())
            container.add_item(
                ui.TextDisplay(
                    f"`{pos_str} / {len_str}`\n{bar}\n\n"
                    f"**Ekleyen:** {requester}\n"
                    f"🔊 `{player.volume}%`  •  🔁 `{loop_label(player.queue.mode)}`  •  📜 Sıra: `{len(player.queue)}`"
                )
            )
        else:
            container.add_item(ui.TextDisplay("🎵 **Şu anda çalan bir parça yok.**"))

        container.add_item(ui.Separator())

        btn_pause = ui.Button(
            emoji="▶️" if player.paused else "⏸️",
            style=discord.ButtonStyle.secondary,
            custom_id="music_pause",
        )
        btn_skip = ui.Button(
            emoji="⏭️",
            style=discord.ButtonStyle.secondary,
            custom_id="music_skip",
        )
        btn_loop = ui.Button(
            emoji="🔁",
            style=discord.ButtonStyle.primary if player.queue.mode != wavelink.QueueMode.normal else discord.ButtonStyle.secondary,
            custom_id="music_loop",
        )
        btn_stop = ui.Button(
            emoji="⏹️",
            style=discord.ButtonStyle.danger,
            custom_id="music_stop",
        )
        btn_pause.callback = self.on_pause
        btn_skip.callback = self.on_skip
        btn_loop.callback = self.on_loop
        btn_stop.callback = self.on_stop
        container.add_item(ui.ActionRow(btn_pause, btn_skip, btn_loop, btn_stop))

        btn_queue = ui.Button(
            label="Sıra",
            emoji="📜",
            style=discord.ButtonStyle.secondary,
            custom_id="music_queue",
        )
        btn_panel = ui.Button(
            label="Kontrol Paneli",
            emoji="🎛️",
            style=discord.ButtonStyle.secondary,
            custom_id="music_panel",
        )
        btn_refresh = ui.Button(
            emoji="🔄",
            style=discord.ButtonStyle.secondary,
            custom_id="music_refresh",
        )
        btn_queue.callback = self.on_queue
        btn_panel.callback = self.on_panel
        btn_refresh.callback = self.on_refresh
        container.add_item(ui.ActionRow(btn_queue, btn_panel, btn_refresh))

        if player.queue:
            container.add_item(ui.TextDisplay(f"*Sıradaki: {player.queue[0].title}*"))
        else:
            container.add_item(ui.TextDisplay("*Kuyrukta bekleyen parça yok.*"))

        self.add_item(container)

    async def _check_voice(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.voice or not self.player.connected or interaction.user.voice.channel != self.player.channel:
            await interaction.response.send_message("Botla aynı ses kanalında olmalısın.", ephemeral=True)
            return False
        return True

    async def on_pause(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        await self.player.pause(not self.player.paused)
        await interaction.response.edit_message(view=NowPlayingLayout(self.cog, self.player))

    async def on_skip(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        await interaction.response.defer()
        if self.player.queue:
            next_track = self.player.queue.get()
            await self.player.play(next_track, replace=True)
            await interaction.followup.send(f"⏭️ {interaction.user.mention} şarkıyı geçti.", delete_after=4)
        else:
            await self.player.stop(force=True)
            await interaction.followup.send(f"⏭️ {interaction.user.mention} şarkıyı geçti (sırada başka parça yok).", delete_after=4)

    async def on_loop(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        order = {
            wavelink.QueueMode.normal: wavelink.QueueMode.loop,
            wavelink.QueueMode.loop: wavelink.QueueMode.loop_all,
            wavelink.QueueMode.loop_all: wavelink.QueueMode.normal,
        }
        self.player.queue.mode = order[self.player.queue.mode]
        await interaction.response.edit_message(view=NowPlayingLayout(self.cog, self.player))

    async def on_stop(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        self.player.queue.clear()
        await self.player.disconnect()
        await interaction.response.send_message(f"⏹️ {interaction.user.mention} müziği durdurdu.")

    async def on_queue(self, interaction: discord.Interaction):
        if not self.player.queue:
            await interaction.response.send_message("Kuyrukta bekleyen parça yok.", ephemeral=True)
            return
        lines = [f"`{i}.` **{t.title}** (`{format_ms(t.length)}`)" for i, t in enumerate(list(self.player.queue)[:15], start=1)]
        if len(self.player.queue) > 15:
            lines.append(f"*...ve {len(self.player.queue) - 15} parça daha*")
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    async def on_panel(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        await interaction.response.send_message(view=ControlPanelLayout(self.cog, self.player), ephemeral=True)

    async def on_refresh(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=NowPlayingLayout(self.cog, self.player))


class ControlPanelLayout(ui.LayoutView):
    """Tek tıkla anında çalışan Ses, Hız ve Bas kontrol paneli."""

    def __init__(self, cog: "MusicCog", player: wavelink.Player):
        super().__init__(timeout=180)
        self.cog = cog
        self.player = player
        meta = cog.get_meta(player.guild.id)

        container = ui.Container(accent_colour=discord.Colour.dark_embed())
        track_title = player.current.title if player.current else "Parça Yok"
        container.add_item(
            ui.TextDisplay(
                f"🎛️ **Müzik Kontrolleri** (Tek tıkla aktif olur)\n**{track_title}**\n\n"
                f"🔊 `{player.volume}%`  •  ⏱️ `Hız: {meta['speed']}x`  •  🎚️ `Bas: {meta['bass']}`"
            )
        )
        container.add_item(ui.Separator())

        vol_buttons = []
        for val in (50, 80, 100, 125):
            btn = ui.Button(
                label=f"%{val}",
                emoji="🔊" if val == 80 else None,
                style=discord.ButtonStyle.primary if player.volume == val else discord.ButtonStyle.secondary,
                custom_id=f"cp_vol_{val}",
            )
            btn.callback = self._make_vol_callback(val)
            vol_buttons.append(btn)
        container.add_item(ui.ActionRow(*vol_buttons))

        speed_buttons = []
        for val, label in (("0.85", "0.85x Slow"), ("1.0", "1.0x Normal"), ("1.2", "1.2x Hızlı")):
            btn = ui.Button(
                label=label,
                style=discord.ButtonStyle.primary if meta["speed"] == val else discord.ButtonStyle.secondary,
                custom_id=f"cp_spd_{val}",
            )
            btn.callback = self._make_speed_callback(val)
            speed_buttons.append(btn)
        container.add_item(ui.ActionRow(*speed_buttons))

        bass_buttons = []
        for val, label in (("Kapalı", "Bas Kapalı"), ("Orta", "Bas Orta"), ("Yüksek", "Bas Yüksek")):
            btn = ui.Button(
                label=label,
                style=discord.ButtonStyle.primary if meta["bass"] == val else discord.ButtonStyle.secondary,
                custom_id=f"cp_bass_{val}",
            )
            btn.callback = self._make_bass_callback(val)
            bass_buttons.append(btn)

        reset_btn = ui.Button(
            label="Sıfırla",
            emoji="↩️",
            style=discord.ButtonStyle.danger,
            custom_id="cp_reset",
        )
        reset_btn.callback = self._on_reset
        bass_buttons.append(reset_btn)
        container.add_item(ui.ActionRow(*bass_buttons))

        self.add_item(container)

    async def _check_voice(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.voice or not self.player.connected or interaction.user.voice.channel != self.player.channel:
            await interaction.response.send_message("Botla aynı ses kanalında olmalısın.", ephemeral=True)
            return False
        return True

    async def _apply_filters(self):
        meta = self.cog.get_meta(self.player.guild.id)
        filters: wavelink.Filters = self.player.filters
        filters.reset()

        speed = float(meta["speed"])
        bass = meta["bass"]

        if speed != 1.0:
            filters.timescale.set(speed=speed, pitch=1.0, rate=1.0)

        if bass == "Orta":
            filters.equalizer.set(
                bands=[
                    {"band": 0, "gain": 0.25},
                    {"band": 1, "gain": 0.20},
                    {"band": 2, "gain": 0.14},
                ]
            )
        elif bass == "Yüksek":
            filters.equalizer.set(
                bands=[
                    {"band": 0, "gain": 0.42},
                    {"band": 1, "gain": 0.32},
                    {"band": 2, "gain": 0.22},
                ]
            )

        await self.player.set_filters(filters, seek=True)

    async def _refresh_both(self, interaction: discord.Interaction):
        await interaction.edit_original_response(view=ControlPanelLayout(self.cog, self.player))
        meta = self.cog.get_meta(self.player.guild.id)
        main_msg: discord.Message | None = meta.get("message")
        if main_msg:
            try:
                await main_msg.edit(view=NowPlayingLayout(self.cog, self.player))
            except Exception:
                pass

    def _make_vol_callback(self, val: int):
        async def callback(interaction: discord.Interaction):
            if not await self._check_voice(interaction):
                return
            await interaction.response.defer()
            await self.player.set_volume(val)
            await self._refresh_both(interaction)
        return callback

    def _make_speed_callback(self, val: str):
        async def callback(interaction: discord.Interaction):
            if not await self._check_voice(interaction):
                return
            await interaction.response.defer()
            meta = self.cog.get_meta(self.player.guild.id)
            meta["speed"] = val
            await self._apply_filters()
            await self._refresh_both(interaction)
        return callback

    def _make_bass_callback(self, val: str):
        async def callback(interaction: discord.Interaction):
            if not await self._check_voice(interaction):
                return
            await interaction.response.defer()
            meta = self.cog.get_meta(self.player.guild.id)
            meta["bass"] = val
            await self._apply_filters()
            await self._refresh_both(interaction)
        return callback

    async def _on_reset(self, interaction: discord.Interaction):
        if not await self._check_voice(interaction):
            return
        await interaction.response.defer()
        meta = self.cog.get_meta(self.player.guild.id)
        meta["speed"] = "1.0"
        meta["bass"] = "Kapalı"
        await self.player.set_volume(80)
        await self._apply_filters()
        await self._refresh_both(interaction)


class MusicCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.meta: dict[int, dict] = {}
        self.failed_nodes: set[str] = set()

    def get_meta(self, guild_id: int) -> dict:
        if guild_id not in self.meta:
            self.meta[guild_id] = {"requester": "Bilinmiyor", "speed": "1.0", "bass": "Kapalı", "message": None}
        return self.meta[guild_id]

    def _pick_best_node(self) -> wavelink.Node | None:
        connected = [
            n for n in wavelink.Pool.nodes.values()
            if n.status == wavelink.NodeStatus.CONNECTED and n.identifier not in self.failed_nodes
        ]
        if not connected:
            self.failed_nodes.clear()
            connected = [n for n in wavelink.Pool.nodes.values() if n.status == wavelink.NodeStatus.CONNECTED]
        if not connected:
            return None
        return min(connected, key=lambda n: len(n.players))

    async def cog_load(self):
        nodes: list[wavelink.Node] = []

        custom_uri = os.getenv("LAVALINK_URI", "").strip()
        custom_pass = os.getenv("LAVALINK_PASSWORD", "").strip()
        if custom_uri and custom_pass:
            nodes.append(wavelink.Node(identifier="Custom-Node", uri=custom_uri, password=custom_pass))

        for cfg in PUBLIC_NODES:
            nodes.append(wavelink.Node(identifier=cfg["identifier"], uri=cfg["uri"], password=cfg["password"]))

        await wavelink.Pool.connect(nodes=nodes, client=self.bot, cache_capacity=100)

        if not self.auto_restart.is_running():
            self.auto_restart.start()

    def cog_unload(self):
        if self.auto_restart.is_running():
            self.auto_restart.cancel()

    @tasks.loop(hours=12)
    async def auto_restart(self):
        # İlk açılışta hemen yeniden başlatma
        if self.auto_restart.current_loop == 0:
            return

        # Aktif müzik çalan kanal varsa bitmesini bekle (en fazla 1 saat)
        for _ in range(60):
            aktif_mi = any(
                getattr(g.voice_client, "playing", False)
                for g in self.bot.guilds
            )
            if not aktif_mi:
                break
            await asyncio.sleep(60)

        print("Planlı 12 saatlik yeniden başlatma tetiklendi, servis yenileniyor...")
        os._exit(1)

    @auto_restart.before_loop
    async def before_auto_restart(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_wavelink_node_ready(self, payload: wavelink.NodeReadyEventPayload):
        self.failed_nodes.discard(payload.node.identifier)
        print(f"Ses sunucusu hazır: {payload.node.identifier}")

    @commands.Cog.listener()
    async def on_wavelink_track_start(self, payload: wavelink.TrackStartEventPayload):
        player = payload.player
        if not player:
            return
        meta = self.get_meta(player.guild.id)
        msg: discord.Message | None = meta.get("message")
        if msg:
            try:
                await msg.edit(view=NowPlayingLayout(self, player))
            except Exception:
                pass

    @commands.Cog.listener()
    async def on_wavelink_track_exception(self, payload: wavelink.TrackExceptionEventPayload):
        """YouTube'dan çekilen bir parça çalamazsa otomatik SoundCloud / YT Music yedeğini dener."""
        player = payload.player
        track = payload.track
        if not player or not track:
            return

        already_retried = getattr(track, "extras", None) and getattr(track.extras, "fallback_tried", False)
        if not already_retried:
            fallback_query = f"{track.author} {track.title}".strip()
            for source in ("scsearch", "ytmsearch"):
                try:
                    found = await asyncio.wait_for(
                        wavelink.Playable.search(fallback_query, source=source, node=player.node),
                        timeout=6.0,
                    )
                    if found:
                        alt = found[0]
                        orig_req = (
                            getattr(track, "extras", None)
                            and getattr(track.extras, "requester", None)
                            or self.get_meta(player.guild.id).get("requester", "Bilinmiyor")
                        )
                        alt.extras = {"requester": orig_req, "fallback_tried": True}
                        await player.play(alt, replace=True)
                        return
                except Exception:
                    continue

        await self._play_next_in_queue(player)

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload: wavelink.TrackEndEventPayload):
        player = payload.player
        if not player:
            return

        if payload.reason in ("replaced", "stopped", "cleanup"):
            return

        if payload.reason == "finished":
            if player.queue.mode == wavelink.QueueMode.loop and payload.track:
                await player.play(payload.track, replace=True)
                return
            if player.queue.mode == wavelink.QueueMode.loop_all and payload.track:
                await player.queue.put_wait(payload.track)

        await self._play_next_in_queue(player)

    async def _play_next_in_queue(self, player: wavelink.Player):
        meta = self.get_meta(player.guild.id)
        if player.queue:
            next_track = player.queue.get()
            await player.play(next_track, replace=True)
        else:
            msg: discord.Message | None = meta.get("message")
            if msg:
                try:
                    await msg.edit(view=NowPlayingLayout(self, player))
                except Exception:
                    pass

    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return
        player: wavelink.Player | None = member.guild.voice_client  # type: ignore
        if player and player.connected and player.channel:
            if len([m for m in player.channel.members if not m.bot]) == 0:
                player.queue.clear()
                await player.disconnect()

    async def _search_smart(self, query: str, node: wavelink.Node | None = None) -> wavelink.Search:
        cleaned = " ".join(clean_query(query).split())
        is_url = cleaned.startswith(("http://", "https://"))

        if is_url:
            return await asyncio.wait_for(wavelink.Playable.search(cleaned, node=node), timeout=8.0)

        search_sources = ["ytsearch", "ytmsearch", "spsearch", "scsearch"]
        for source in search_sources:
            try:
                tracks = await asyncio.wait_for(
                    wavelink.Playable.search(cleaned, source=source, node=node),
                    timeout=6.0,
                )
                if tracks:
                    return tracks
            except Exception:
                continue

        return []

    async def _connect_healthy_player(self, channel: discord.VoiceChannel) -> wavelink.Player:
        tried: set[str] = set()
        last_err: Exception | None = None

        for _ in range(len(wavelink.Pool.nodes) or 1):
            node = self._pick_best_node()
            if not node or node.identifier in tried:
                break
            tried.add(node.identifier)

            try:
                def factory(client: discord.Client, ch: discord.abc.Connectable) -> wavelink.Player:
                    return wavelink.Player(client, ch, nodes=[node])

                player = await asyncio.wait_for(
                    channel.connect(cls=factory, self_deaf=True, reconnect=False),
                    timeout=8.0,
                )
                await player.set_volume(80)
                return player
            except Exception as err:
                last_err = err
                self.failed_nodes.add(node.identifier)
                if channel.guild.voice_client:
                    try:
                        await channel.guild.voice_client.disconnect(force=True)
                    except Exception:
                        pass

        raise RuntimeError(f"Ses kanalına bağlanılamadı: {last_err}")

    async def _handle_play(self, interaction: discord.Interaction, query: str, play_now: bool):
        if not interaction.user.voice or not interaction.user.voice.channel:
            await interaction.response.send_message("Önce bir ses kanalına katılmalısın.", ephemeral=True)
            return

        if not self._pick_best_node():
            await interaction.response.send_message("Ses sunucuları şu an bağlanıyor, 5 saniye sonra tekrar dene.", ephemeral=True)
            return

        await interaction.response.defer(thinking=True)
        target_channel = interaction.user.voice.channel

        try:
            player: wavelink.Player | None = interaction.guild.voice_client  # type: ignore
            if not player or not player.connected:
                if player:
                    await player.disconnect(force=True)
                player = await self._connect_healthy_player(target_channel)
            elif player.channel != target_channel:
                await asyncio.wait_for(player.move_to(target_channel), timeout=6.0)
        except Exception as e:
            await interaction.followup.send(f"Ses odasına bağlanırken sorun oluştu: `{e}`")
            return

        player.autoplay = wavelink.AutoPlayMode.disabled

        try:
            tracks = await self._search_smart(query, node=player.node)
        except asyncio.TimeoutError:
            await interaction.followup.send("Arama zaman aşımına uğradı, tekrar dene.")
            return
        except Exception as e:
            await interaction.followup.send(f"Şarkı aranırken hata oluştu: `{e}`")
            return

        if not tracks:
            await interaction.followup.send("Aramana uygun sonuç bulunamadı.")
            return

        meta = self.get_meta(interaction.guild.id)
        meta["requester"] = interaction.user.mention

        if play_now:
            player.queue.clear()
            track = tracks[0]
            track.extras = {"requester": interaction.user.mention}
            await player.play(track, replace=True)

            old_msg: discord.Message | None = meta.get("message")
            if old_msg:
                try:
                    await old_msg.delete()
                except Exception:
                    pass

            sent = await interaction.followup.send(view=NowPlayingLayout(self, player), wait=True)
            meta["message"] = sent
            return

        if isinstance(tracks, wavelink.Playlist):
            for t in tracks:
                t.extras = {"requester": interaction.user.mention}
            await player.queue.put_wait(tracks)
            added_text = f"📜 **{tracks.name}** listesinden `{len(tracks)}` parça sıraya eklendi ({interaction.user.mention})."
        else:
            track = tracks[0]
            track.extras = {"requester": interaction.user.mention}
            await player.queue.put_wait(track)
            added_text = f"➕ Sıraya eklendi (`#{len(player.queue)}`): **[{track.title}]({track.uri})** • Ekleyen: {interaction.user.mention}"

        if not player.playing:
            await player.play(player.queue.get(), replace=True)
            sent = await interaction.followup.send(view=NowPlayingLayout(self, player), wait=True)
            meta["message"] = sent
        else:
            await interaction.followup.send(added_text)
            if meta.get("message"):
                try:
                    await meta["message"].edit(view=NowPlayingLayout(self, player))
                except Exception:
                    pass

    @app_commands.command(name="pub", description="Eski sırayı temizler ve yazdığın şarkıyı anında çalar.")
    @app_commands.describe(sarki="Şarkı adı veya YouTube / Spotify / SoundCloud linki")
    async def pub(self, interaction: discord.Interaction, sarki: str):
        await self._handle_play(interaction, sarki, play_now=True)

    @app_commands.command(name="sirayaekle", description="Çalan şarkıyı bozmadan sıraya yeni şarkı veya liste ekler.")
    @app_commands.describe(sarki="Sıraya eklenecek şarkı adı veya linki")
    async def sirayaekle(self, interaction: discord.Interaction, sarki: str):
        await self._handle_play(interaction, sarki, play_now=False)

    @app_commands.command(name="sira", description="Kuyrukta bekleyen şarkı listesini gösterir.")
    async def sira(self, interaction: discord.Interaction):
        player: wavelink.Player | None = interaction.guild.voice_client  # type: ignore
        if not player or (not player.current and not player.queue):
            await interaction.response.send_message("Şu anda çalan veya sırada bekleyen şarkı yok.", ephemeral=True)
            return

        lines = []
        if player.current:
            lines.append(f"🎵 **Şimdi Çalıyor:** [{player.current.title}]({player.current.uri}) (`{format_ms(player.current.length)}`)\n")
        if player.queue:
            lines.append("**Sıradakiler:**")
            for idx, item in enumerate(list(player.queue)[:15], start=1):
                lines.append(f"`{idx}.` **{item.title}** (`{format_ms(item.length)}`)")
            if len(player.queue) > 15:
                lines.append(f"*...ve {len(player.queue) - 15} parça daha*")
        else:
            lines.append("*Kuyrukta bekleyen başka parça yok.*")

        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @app_commands.command(name="gec", description="Çalan şarkıyı anında geçer.")
    async def gec(self, interaction: discord.Interaction):
        player: wavelink.Player | None = interaction.guild.voice_client  # type: ignore
        if not player or not player.playing:
            await interaction.response.send_message("Şu anda çalan bir şarkı yok.", ephemeral=True)
            return
        if player.queue:
            await player.play(player.queue.get(), replace=True)
        else:
            await player.stop(force=True)
        await interaction.response.send_message(f"⏭️ {interaction.user.mention} şarkıyı geçti.")

    @app_commands.command(name="dongu", description="Döngü modunu değiştirir (Kapalı / Tek Şarkı / Tüm Sıra).")
    async def dongu(self, interaction: discord.Interaction):
        player: wavelink.Player | None = interaction.guild.voice_client  # type: ignore
        if not player:
            await interaction.response.send_message("Şu anda bir ses kanalında değilim.", ephemeral=True)
            return
        order = {
            wavelink.QueueMode.normal: wavelink.QueueMode.loop,
            wavelink.QueueMode.loop: wavelink.QueueMode.loop_all,
            wavelink.QueueMode.loop_all: wavelink.QueueMode.normal,
        }
        player.queue.mode = order[player.queue.mode]
        await interaction.response.send_message(f"🔁 Döngü modu: **{loop_label(player.queue.mode)}**")

    @app_commands.command(name="dur", description="Müziği durdurur ve botu sesten çıkarır.")
    async def dur(self, interaction: discord.Interaction):
        player: wavelink.Player | None = interaction.guild.voice_client  # type: ignore
        if player and player.connected:
            player.queue.clear()
            await player.disconnect()
            await interaction.response.send_message(f"⏹️ {interaction.user.mention} müziği durdurdu.")
        else:
            await interaction.response.send_message("Şu anda bir ses kanalında değilim.", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(MusicCog(bot))
