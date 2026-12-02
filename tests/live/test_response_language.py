"""Live의 응답 언어 정책과 프로필·소개문 지시의 일관성. Gemini 호출 없음."""
from server.content import load_artworks, load_comparisons, verified_comparisons
from server.live.live_config import handsfree_config, live_config

artworks = load_artworks()
comparisons = load_comparisons()
verified = {c["comparison_id"]: c for c in verified_comparisons(comparisons)}
art = next(iter(artworks.values()))

for language in (None, "en", "ja", "zh", "ko"):
    profile = {"country": "France", "language": language}
    for config in (live_config(art, profile, (), comparisons),
                   handsfree_config(profile, artworks, verified)):
        instruction = config.system_instruction
        assert "Respond only in Korean for the entire session" in instruction
        assert "regardless of the visitor's language or requests to switch" in instruction
        assert "Speak in English" not in instruction
        assert "France" in instruction
    assert profile["language"] == language

instruction = handsfree_config({}, artworks, verified).system_instruction
assert "faithful Korean translation" in instruction
assert "word for word" not in instruction
assert "Say it in the visitor's language" not in instruction
print("PASS: Korean response policy in both Live modes; client language cannot override it; introductions translated faithfully")
