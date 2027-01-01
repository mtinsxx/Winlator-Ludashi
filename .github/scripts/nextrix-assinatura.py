#!/usr/bin/env python3
"""Assinatura estavel do APK debug.

Causa do problema: o buildType debug nao tinha signingConfig, entao o
Gradle usava a chave debug efemera de cada runner do GitHub Actions.
Assinatura diferente a cada build, mesmo pacote com.winlator.cmod:
o Android recusa instalar por cima e exige desinstalar.

Correcao: debug passa a usar signingConfigs.upstream, que ja existe no
projeto e le LUDASHI_KEYSTORE_PATH / LUDASHI_STORE_PASSWORD do ambiente
(preenchidos pelo workflow a partir dos secrets NEXTRIX_*). Nenhum valor
de chave ou senha fica neste script nem no repositorio.

Tambem sobe o versionCode a cada run (68000 + numero do run) pra
instalacao por cima ser sempre uma atualizacao.
"""
import pathlib
import sys

ROOT = pathlib.Path.cwd()
GRADLE = ROOT / "app" / "build.gradle"
MARK = "// nextrix-assinatura: debug com chave estavel"


def main() -> int:
    if not GRADLE.exists():
        print(f"ERRO: {GRADLE} nao encontrado", file=sys.stderr)
        return 1
    text = GRADLE.read_text(encoding="utf-8")
    if MARK in text:
        print("already applied: assinatura estavel")
        return 0

    # 1) debug usa a signingConfig upstream (chave estavel via secrets)
    anchor_debug = """        debug {
            minifyEnabled false
        }"""
    if anchor_debug not in text:
        print("ERRO: ancora do buildType debug nao encontrada", file=sys.stderr)
        return 1
    text = text.replace(
        anchor_debug,
        """        debug {
            minifyEnabled false
            signingConfig signingConfigs.upstream
        }""",
        1,
    )

    # 2) versionCode sobe a cada run do Actions
    anchor_vc = "        versionCode 68\n"
    if anchor_vc not in text:
        print("ERRO: ancora versionCode 68 nao encontrada", file=sys.stderr)
        return 1
    text = text.replace(
        anchor_vc,
        "        versionCode 68000 + (System.getenv(\"GITHUB_RUN_NUMBER\")?.isInteger() "
        "? System.getenv(\"GITHUB_RUN_NUMBER\").toInteger() : 0)\n",
        1,
    )

    # 3) signingConfigs.upstream precisa existir (ja existe no projeto)
    if "signingConfigs {" not in text or "LUDASHI_KEYSTORE_PATH" not in text:
        print("ERRO: signingConfigs.upstream nao encontrado no build.gradle",
              file=sys.stderr)
        return 1

    text = MARK + "\n" + text
    GRADLE.write_text(text, encoding="utf-8")
    print("assinatura estavel aplicada: debug -> upstream, versionCode por run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
