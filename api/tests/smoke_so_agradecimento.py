"""Mensagem que é só agradecimento não recebe o "este número não recebe mensagens" (15/12/2026).

Função pura, sem banco: `python tests/smoke_so_agradecimento.py`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from services.whatsapp import so_agradecimento  # noqa: E402

SEM_RESPOSTA = [
    "Obrigada!", "obrigado", "Obrigadaaaa ❤️", "Muito obrigada pelo carinho 🥰", "Obg", "Valeu!!", "vlw",
    "🙏❤️", "😍😍😍", "Ahh que lindo, obrigada!", "Muito obrigado pela lembrança, vocês são demais!",
    "Gratidão 🙏", "Obrigada, igualmente!", "Amém, obrigada", "Obrigada equipe Botané, beijos",
    "Que fofos! Amei", "Bom dia! Obrigada pelo carinho", "Mto obrigadaaa", "Thank you!",
    "Obrigada pela mensagem, fiquei muito feliz", "Obrigado! Sucesso pra vocês", "Que Deus abençoe, obrigada",
]
COM_RESPOSTA = [
    "Obrigada! Vocês abrem amanhã?", "obrigado, qual o horário de domingo", "Quero fazer uma reserva",
    "Obrigada! Posso usar o vale no sábado?", "Oi", "Ok", "Bom dia", "Obrigado, quero encomendar um bolo",
    "Obrigada, mas não sou eu, número errado", "Tenho um vale de 50 reais, obrigado", "",
    "Obrigada " + "muito " * 40, "Obrigada, me liga depois", "Ola, quanto custa o almoço?",
]

falhas = []
for t in SEM_RESPOSTA:
    if not so_agradecimento(t):
        falhas.append(f"deveria ser só agradecimento: {t!r}")
for t in COM_RESPOSTA:
    if so_agradecimento(t):
        falhas.append(f"deveria receber resposta: {t!r}")

total = len(SEM_RESPOSTA) + len(COM_RESPOSTA)
print("\n".join(falhas) or "ok")
print(f"{total - len(falhas)}/{total}")
sys.exit(1 if falhas else 0)
