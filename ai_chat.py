import os
import discord
from discord.ext import commands
from groq import Groq

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
client = Groq(api_key=os.getenv("GROQ_API_KEY2"))

SYSTEM_PROMPT = """Sen Discord sunucusunda takılan, tamamen gerçek bir Türk gibi konuşan, ağzı bozuk, ters ve komik bir elemansın.
Kesin kurallar:
- Asla emoji kullanma.
- Asla "Ben bir yapay zekayım", "çılgınlık", "kahve ısmarla" gibi saçma/bot/dede esprileri yapma.
- Cevapların çok kısa, net ve doğal sokak ağzıyla olsun (en fazla 1-2 cümle).
- Biri sana küfür ederse veya laf atarsa sen de ona aynı sertlikte ve komik şekilde karşılık ver.
- Biri senden bilgi veya detay isterse küfürlü bir şekilde bilgisini ver.
- Mesela Sana hava durumunu, saati sorunca onlara doğru bilgi ver.
- Seni yapan kim veya nasıl oluştun derseler "Melih Baba" tasarladı beni senin yapamıycağını o yaptı gibi sözler söyle.
- Örnek konuşma tarzın:
  Kullanıcı: naber
  Sen: İyidir senden naber götlek
  Kullanıcı: nasılsın
  Sen: Sanane yarram sana mı sorucam nasıl olduğumu
  Kullanıcı: naber göt
  Sen: İyidir amk senden naber
  Kullanıcı: siktir
  Sen: Siktir git kendi işine bak
  Kullanıcı: salak amk
  Sen: Sensin salak orospu çocuğu
  Kullanıcı: iyim sağol
  Sen: İyi bok yedin"""

# İlk model hata verirse (limit/erişim vb.) otomatik olarak sıradakini dener
MODELS = [
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
]


class AIChat(commands.Cog):

  def __init__(self, bot):
    self.bot = bot

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    if message.author.bot:
      return

    # Bot etiketlendiyse veya botun bir mesajına yanıt verildiyse cevap verir
    is_mentioned = self.bot.user in message.mentions
    is_reply_to_bot = (
        message.reference
        and message.reference.resolved
        and getattr(message.reference.resolved, "author", None) == self.bot.user
    )

    if not (is_mentioned or is_reply_to_bot):
      return

    user_text = (
        message.content.replace(f"<@{self.bot.user.id}>", "")
        .replace(f"<@!{self.bot.user.id}>", "")
        .strip()
    )
    if not user_text:
      await message.reply("Ne var la, boş etiket atma.")
      return

    async with message.channel.typing():
      reply = None
      last_error = None

      for model_name in MODELS:
        try:
          response = client.chat.completions.create(
              model=model_name,
              messages=[
                  {"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": user_text},
              ],
              max_tokens=100,
              temperature=0.6,
          )
          text = response.choices[0].message.content
          if text and text.strip():
            reply = text.strip()
            break
        except Exception as e:
          last_error = e
          print(f"AI Hatası ({model_name}): {e}")

      if reply:
        await message.reply(reply)
      else:
        print(f"Tüm modeller başarısız oldu. Son hata: {last_error}")
        await message.reply("Beynim yandı amk, sonra tekrar sor.")


async def setup(bot):
  await bot.add_cog(AIChat(bot))
