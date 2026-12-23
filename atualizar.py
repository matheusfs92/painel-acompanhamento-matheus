#!/usr/bin/env python3
"""Atualiza tarefas do Painel do Matheus sem editar JSON na mão.

Exemplos:
  python3 atualizar.py --listar
  python3 atualizar.py --id felipe-lupion-print --etapa 4 --feita
  python3 atualizar.py --id post-corte-silencioso --status "publicando" --categoria agora
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ARQUIVO = Path(__file__).with_name("dados.json")


def carregar():
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def salvar(dados):
    dados["atualizado_em"] = datetime.now(ZoneInfo("America/Sao_Paulo")).isoformat(timespec="seconds")
    ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def porcentagem(tarefa):
    total = len(tarefa["etapas"]) or 1
    feitas = sum(1 for e in tarefa["etapas"] if e["feita"])
    return round(feitas / total * 100), feitas, total


def main():
    p = argparse.ArgumentParser(description="Atualiza o Painel do Matheus")
    p.add_argument("--listar", action="store_true", help="lista tarefas e porcentagens")
    p.add_argument("--id", help="id da tarefa")
    p.add_argument("--etapa", type=int, help="número da etapa, começando em 1")
    p.add_argument("--feita", action="store_true", help="marca a etapa como feita")
    p.add_argument("--desfazer", action="store_true", help="marca a etapa como não feita")
    p.add_argument("--status", help="novo status visível")
    p.add_argument("--categoria", choices=["agora", "aguardando", "guardado", "concluido"])
    p.add_argument("--proximo", help="novo próximo passo")
    p.add_argument("--sem-publicar", action="store_true",
                   help="só grava local; por padrão sincroniza, publica e confere ao vivo")
    args = p.parse_args()

    dados = carregar()
    if args.listar or not args.id:
        for t in dados["tarefas"]:
            valor, feitas, total = porcentagem(t)
            print(f"{valor:3d}%  {feitas}/{total}  {t['id']}  {t['titulo']}  [{t['status']}]")
        return

    tarefa = next((t for t in dados["tarefas"] if t["id"] == args.id), None)
    if tarefa is None:
        raise SystemExit(f"Tarefa não encontrada: {args.id}")

    if args.etapa:
        if not 1 <= args.etapa <= len(tarefa["etapas"]):
            raise SystemExit("Número de etapa fora da lista")
        if args.feita:
            tarefa["etapas"][args.etapa - 1]["feita"] = True
        if args.desfazer:
            tarefa["etapas"][args.etapa - 1]["feita"] = False
    if args.status:
        tarefa["status"] = args.status
    if args.categoria:
        tarefa["categoria"] = args.categoria
    if args.proximo:
        tarefa["proximo_passo"] = args.proximo

    salvar(dados)
    valor, feitas, total = porcentagem(tarefa)
    print(f"{tarefa['titulo']}: {valor}% ({feitas}/{total}) [{tarefa['status']}]")
    if not args.sem_publicar:
        sincronizador = Path(__file__).with_name("sincronizar_publicar.py")
        subprocess.run([sys.executable, str(sincronizador), "--verificar"], check=True)


if __name__ == "__main__":
    main()
