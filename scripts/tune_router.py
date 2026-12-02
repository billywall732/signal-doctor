"""Tune the router's probability cutoffs (playbooks and off_topic) on the DEV phrases below, then report
the chosen setting once on the untouched test set in tests/test_router.py. No API calls.

    python scripts/tune_router.py          # dev grid
    python scripts/tune_router.py --test   # final numbers on the test set (C and CUTOFF from router.py)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from signal_doctor.rag import router as r  # noqa: E402
from signal_doctor.rag.ingest import embed_model  # noqa: E402

# Dev set: new phrases, not intents and not test phrases. Used only for tuning.
DEV = [
    ("our internet died about an hour ago", "internet_down"),
    ("phone shows SOS in the corner", "cell_no_service"),
    ("youtube is so slow it barely plays", "wifi_slow_all"),
    ("my kindle won't get on the wifi, the rest are fine", "wifi_one_device"),
    ("the wifi is weak in the master bedroom", "wifi_weak_rooms"),
    ("wifi drops every night around 8", "wifi_drops_congestion"),
    ("our wifi network vanished", "wifi_none"),
    ("coffee shop wifi connects but pages never load", "wifi_connected_no_internet"),
    ("how do i cancel my cable internet", "billing_account"),
    ("the orbi satellite is blinking magenta", "mesh_extender"),
    ("what does a blinking white light on the modem mean", "lights"),
    ("what's the safe way to unplug the router", "restart"),
    ("speedtest says 40 but i'm paying for 400", "slower_than_plan"),
    ("when everyone is home the internet is useless", "too_many_devices"),
    ("my messages to my mom show not delivered", "cell_texts"),
    ("my calls end randomly mid-conversation", "cell_dropped_calls"),
    ("i only get one bar of cell signal in my kitchen", "cell_home_signal"),
    ("wifi calling won't turn on", "cell_wifi_calling"),
    ("my garage door opener stopped working", "off_topic"),
    ("what's a good movie to watch tonight", "off_topic"),
    ("should I get rid of my mesh?", "mesh_extender"),
    ("el internet se cayó hace una hora", "internet_down"),
    ("el teléfono solo dice SOS", "cell_no_service"),
    ("youtube va lentísimo en todos los aparatos", "wifi_slow_all"),
    ("la tablet de mi mamá no agarra el wifi y lo demás sí", "wifi_one_device"),
    ("en la recámara de atrás el wifi es débil", "wifi_weak_rooms"),
    ("todas las noches como a las 8 se cae el wifi", "wifi_drops_congestion"),
    ("ya no existe la red de wifi de la casa", "wifi_none"),
    ("en el café dice conectado pero no abren las páginas", "wifi_connected_no_internet"),
    ("quiero cancelar el internet", "billing_account"),
    ("el satélite de la malla parpadea", "mesh_extender"),
    ("qué significa la luz blanca que parpadea en el módem", "lights"),
    ("cuál es la manera segura de desconectar el router", "restart"),
    ("la prueba dice 40 y pago 400", "slower_than_plan"),
    ("cuando estamos todos en casa el internet no sirve", "too_many_devices"),
    ("los datos móviles van lentísimos en el trabajo", "cell_slow_data"),
    ("se cortan las llamadas a media plática", "cell_dropped_calls"),
    ("en la cocina solo tengo una barra del celular", "cell_home_signal"),
    ("no puedo activar las llamadas por wifi", "cell_wifi_calling"),
    ("el control del portón no funciona", "off_topic"),
    ("qué película veo hoy", "off_topic"),
    # near misses: on-topic phrases that sound off-topic, and off-topic ones that sound on-topic
    ("my Roku won't connect to wifi", "wifi_one_device"),
    ("Ring doorbell keeps going offline", "wifi_one_device"),
    ("my alexa says it's having trouble connecting", "wifi_one_device"),
    ("la tele no agarra el wifi", "wifi_one_device"),
    ("el termostato perdió la conexión al wifi", "wifi_one_device"),
    ("el timbre ring se desconecta a cada rato", "wifi_one_device"),
    ("my Netflix password", "off_topic"),
    ("TV remote not working", "off_topic"),
    ("how do I change my netflix plan", "off_topic"),
    ("my phone screen is cracked", "off_topic"),
    ("se me olvidó la contraseña de netflix", "off_topic"),
    ("la batería del celular se acaba muy rápido", "off_topic"),
]


class Memo:
    """Embed each phrase once across all the routers this script trains."""

    def __init__(self, embed):
        self.embed, self.cache = embed, {}

    def get_query_embedding(self, text):
        if text not in self.cache:
            self.cache[text] = self.embed.get_query_embedding(text)
        return self.cache[text]


def score(router, cases):
    """(correct, sent to Haiku, wrong, wrong cases) at the router's cutoffs."""
    correct = haiku = 0
    wrong = []
    for text, want in cases:
        label, prob = router.classify(text)
        if not router.confident(label, prob):
            haiku += 1
        elif label == want:
            correct += 1
        else:
            wrong.append(f"{text!r} -> {label} ({prob:.2f}), want {want}")
    return correct, haiku, len(wrong), wrong


def main():
    embed = Memo(embed_model())
    if "--test" in sys.argv:
        import test_router as t

        router = r.Router(embed=embed, client=object())
        cases = t.EN + t.ES + [(text, r.OFF_TOPIC) for text in t.OFF_TOPIC_TEST]
        c, h, w, wrong = score(router, cases)
        print(f"test set ({len(cases)}), C={r.C}, cutoff={router.cutoff}, off-topic cutoff={router.off_topic_cutoff}:"
              f" correct {c}, Haiku {h}, wrong {w}")
        print("\n".join(wrong))
        return
    router = r.Router(embed=embed, client=object())
    for cutoff in (0.6, 0.7, 0.8):
        for off_topic_cutoff in (0.7, 0.8, 0.85, 0.9, 0.95):
            router.cutoff, router.off_topic_cutoff = cutoff, off_topic_cutoff
            c, h, w, wrong = score(router, DEV)
            print(f"C={r.C} cutoff={cutoff} off-topic={off_topic_cutoff}: correct {c:2}, Haiku {h:2}, wrong {w}"
                  f"  {'; '.join(wrong)}")


if __name__ == "__main__":
    main()
