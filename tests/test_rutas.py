"""Rutas configurables y revisión de requisitos (sin red)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rutas  # noqa: E402


def test_valores_por_defecto_son_relativos_a_la_carpeta_del_selector(monkeypatch):
    for v in rutas.VARS.values():
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(rutas, "_yaml", lambda p: {})       # sin config.yaml ni config.local.yaml
    r = rutas.cargar({})
    assert r["proyecto"] == (rutas.RAIZ / "vendor/maquina-referentes-30x").resolve()
    assert r["posts_csv"] == (rutas.RAIZ / "../bilbao-hackathon/bilbao-hackathon/posts.csv").resolve()
    assert r["vault_videos"] == (rutas.RAIZ / "../bilbao-vault-publico/andresbilbao-contenido/videos").resolve()
    assert r["salida"] == (rutas.RAIZ / "salida").resolve()


def test_la_variable_de_entorno_gana_al_config_local(monkeypatch, tmp_path):
    monkeypatch.setattr(rutas, "_yaml", lambda p: {"proyecto": "otro/lugar", "posts_csv": "x.csv"})
    r = rutas.cargar({"PROYECTO20X_DIR": str(tmp_path / "p20x"), "BILBAO_POSTS_CSV": str(tmp_path / "datos" / "posts.csv")})
    assert r["proyecto"] == tmp_path / "p20x" and r["posts_csv"] == tmp_path / "datos" / "posts.csv"
    r = rutas.cargar({})                                    # sin variables: manda lo que dice el yaml (relativo a la carpeta)
    assert r["proyecto"] == (rutas.RAIZ / "otro/lugar").resolve()


def test_el_env_se_busca_primero_en_selector_y_luego_en_proyecto20x(tmp_path):
    p20x = tmp_path / "p20x"
    p20x.mkdir()
    (p20x / ".env").write_text("GEMINI_API_KEY=a\n", encoding="utf-8")
    r = rutas.cargar({"PROYECTO20X_DIR": str(p20x)})
    assert (rutas.RAIZ / ".env") not in r["env_files"] or r["env_files"][0] == rutas.RAIZ / ".env"
    assert p20x / ".env" in r["env_files"]
    r = rutas.cargar({"PROYECTO20X_DIR": str(p20x), "BILBAO_ENV_FILE": str(tmp_path / "mi.env")})
    assert r["env_file"] is None                            # el archivo pedido explícitamente no existe


def test_si_falta_algo_lo_dice_en_espanol_y_como_arreglarlo(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    r = {"proyecto": tmp_path / "no-existe", "posts_csv": tmp_path / "posts.csv", "vault_videos": tmp_path / "vault",
         "env_file": None, "env_files": [], "salida": tmp_path / "salida"}
    p = rutas.verificar(r, fase2=True)
    texto = "\n".join(p)
    assert "posts.csv" in texto and "vault" in texto and "proyecto20x" in texto
    assert "GEMINI_API_KEY" in texto and "YOUTUBE_API_KEY" in texto and "Arreglo" in texto
    assert "SUPABASE" not in texto.upper()
    # fase 1 sola: no pide proyecto20x ni llaves
    t1 = "\n".join(rutas.verificar(r, fase2=False))
    assert "proyecto20x" not in t1 and "GEMINI" not in t1 and "posts.csv" in t1


def test_con_todo_en_su_lugar_no_hay_problemas(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("YOUTUBE_API_KEY", "y")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "youtube_source.py").write_text("", encoding="utf-8")
    (tmp_path / "posts.csv").write_text("id\n", encoding="utf-8")
    (tmp_path / "vault").mkdir()
    (tmp_path / "vault" / "n.md").write_text("---\nid: 1\n---\n", encoding="utf-8")
    r = {"proyecto": tmp_path, "posts_csv": tmp_path / "posts.csv", "vault_videos": tmp_path / "vault",
         "env_file": None, "env_files": [], "salida": tmp_path / "salida"}
    assert rutas.verificar(r) == []


def test_exigir_sale_sin_traceback(tmp_path, monkeypatch, capsys):
    import pytest
    monkeypatch.setattr(rutas, "cargar", lambda: {"proyecto": tmp_path / "x", "posts_csv": tmp_path / "p.csv",
                                                  "vault_videos": tmp_path / "v", "env_file": None, "env_files": [],
                                                  "salida": tmp_path})
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        rutas.exigir()
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "No puedo arrancar todavía" in err and "Traceback" not in err
