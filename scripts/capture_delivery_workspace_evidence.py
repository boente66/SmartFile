"""Render real Qt screenshots of the requests workspace with fictional fixtures.

Run with QT_QPA_PLATFORM=offscreen in an isolated environment. The screenshots
are grabbed from DeliveryWorkspaceView itself after ThemeManager applies each
production theme; no image is synthesized or composited.
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from app.database.database import Database
from app.ui.theme_manager import ThemeManager
from app.views.delivery_workspace_view import DeliveryWorkspaceView


def _request(identifier, user_id, title, status, date, description, assignee_id=None):
    return SimpleNamespace(
        id=identifier, organization_id=1, requested_by_user_id=user_id,
        assigned_to_user_id=assignee_id, title=title, status=status,
        operational_status=status, created_at=date, updated_at=date,
        due_at="2026-09-15T20:00:00+00:00", description=description,
    )


def _delivery(identifier, protocol, sender, recipient, status, date):
    return SimpleNamespace(
        id=identifier, protocol_number=protocol, sender_user_id=sender,
        recipient_user_id=recipient, status=status, created_at=date,
    )


def _render(app, view, target):
    view.show()
    app.processEvents()
    target.parent.mkdir(parents=True, exist_ok=True)
    if not view.grab().save(str(target), "PNG"):
        raise RuntimeError(f"Não foi possível gravar a captura: {target}")


def main():
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("SmartFile")
    stamp = "2026-09-12T12:35:00+00:00"
    users = {1: "Rafael", 2: "Mariana", 3: "Carlos", 4: "Ana", 5: "João", 6: "Paula", 7: "Bruno", 8: "Luiza"}
    departments = {1: "RH", 2: "Contabilidade", 3: "Fiscal", 4: "Financeiro", 5: "Jurídico", 6: "Projetos", 7: "Operações", 8: "Administrativo"}
    requests = [
        _request(11, 1, "Atestado médico", "OPEN", stamp, "Enviar o atestado em PDF para registro no prontuário.", 5),
        _request(12, 2, "Balancete mensal", "IN_PROGRESS", "2026-09-11T12:35:00+00:00", "Balancete de agosto.", 3),
        _request(13, 3, "Nota fiscal de serviço", "ATTENDED", "2026-09-10T12:35:00+00:00", "Competência agosto.", 4),
        _request(14, 4, "Comprovante de pagamento", "DELIVERING", "2026-09-09T12:35:00+00:00", "Comprovante da última parcela.", 2),
        _request(15, 5, "Contrato atualizado", "COMPLETED", "2026-09-08T12:35:00+00:00", "Versão assinada.", 1),
        _request(16, 6, "Planta do projeto", "OPEN", "2026-09-07T12:35:00+00:00", "Enviar a planta aprovada.", 5),
        _request(17, 7, "Relatório de despesas", "OPEN", "2026-09-06T12:35:00+00:00", "Relatório mensal.", 2),
        _request(18, 8, "Ficha cadastral", "OPEN", "2026-09-05T12:35:00+00:00", "Ficha atualizada.", 1),
        _request(19, 3, "Comprovante de endereço", "OPEN", "2026-09-04T12:35:00+00:00", "Comprovante recente.", 4),
        _request(20, 4, "Certidão atualizada", "OPEN", "2026-09-03T12:35:00+00:00", "Certidão em PDF.", 5),
    ]
    outgoing = [_delivery(31, "SF-2026-0031", 2, 1, "DELIVERED", stamp)]
    incoming = [_delivery(32, "SF-2026-0032", 3, 1, "DELIVERED", stamp)]
    scenarios = (
        "entrada", "solicitacao_selecionada", "nova_solicitacao",
        "atendimento", "preparacao", "entregas_recebidas", "entregas_enviadas", "historico",
        "cesta_de_documentos", "envio_preparando", "transferencia_em_andamento",
        "envio_concluido", "falha_transferencia", "comprovante_disponivel",
    )
    output = Path("docs/images/solicitacoes/evidencias")
    with tempfile.TemporaryDirectory(prefix="smartfile-ui-evidence-") as temporary:
        database = Database(str(Path(temporary) / "evidence.sqlite"))
        theme_manager = ThemeManager(app, database)
        for theme in ("light", "dark", "smartfile"):
            theme_manager.theme = theme
            theme_manager.accent = "blue"
            theme_manager.apply()
            for scenario in scenarios:
                view = DeliveryWorkspaceView()
                view.resize(1500, 900)
                view.set_requests(requests, 99, users, departments, {11: "SF-2026-0011"})
                view.set_unread({11})
                view.set_members([SimpleNamespace(id=key, display_name=value) for key, value in users.items()])
                view.set_permissions(SimpleNamespace(has_permission=lambda permission: True))
                view.set_deliveries(
                    outgoing, incoming, user_names=users, departments=departments,
                    document_names={31: "Balancete mensal", 32: "Nota fiscal de serviço"},
                )
                view.set_history([
                    SimpleNamespace(created_at=stamp, description="Recebimento confirmado · SF-2026-0032"),
                    SimpleNamespace(created_at=stamp, description="Entrega enviada · SF-2026-0031"),
                ])
                view.set_basket(SimpleNamespace(
                    items=[
                        SimpleNamespace(logical_name="Balancete mensal.pdf", document_id=81, size=242000),
                        SimpleNamespace(logical_name="Notas fiscais.zip", document_id=82, size=518000),
                    ], total_size=760000,
                ))
                if scenario == "entrada":
                    view._select_stage(0)
                elif scenario == "solicitacao_selecionada":
                    view._select_stage(0)
                    view.requests_list.setCurrentRow(0)
                elif scenario == "nova_solicitacao":
                    view._select_stage(0)
                    view.new_request_button.click()
                elif scenario == "atendimento":
                    view._select_stage(1)
                    view.requests_list.setCurrentRow(0)
                elif scenario == "preparacao":
                    view._select_stage(2)
                    view.requests_list.setCurrentRow(0)
                elif scenario == "entregas_recebidas":
                    view.select_tab("received")
                    view.inbox_list.setCurrentRow(0)
                elif scenario == "entregas_enviadas":
                    view.select_tab("sent")
                    view.sent_list.setCurrentRow(0)
                elif scenario == "cesta_de_documentos":
                    view.tabs.setCurrentWidget(view.basket_panel)
                elif scenario == "envio_preparando":
                    view.select_tab("sent")
                    view.show_transfer_progress(-1, "Preparando documentos — validando arquivos e permissões")
                elif scenario == "transferencia_em_andamento":
                    view.select_tab("sent")
                    view.show_transfer_progress(65, "Enviando ATESTADO MEDICO.pdf")
                elif scenario == "envio_concluido":
                    view.select_tab("sent")
                    view.show_status("Documentos enviados com sucesso. Aguardando confirmação de recebimento.")
                elif scenario == "falha_transferencia":
                    view.select_tab("sent")
                    view.show_status("Destinatário indisponível. Entrega mantida na fila para nova tentativa.")
                elif scenario == "comprovante_disponivel":
                    view.set_deliveries(
                        outgoing, incoming, [31], user_names=users,
                        departments=departments,
                        document_names={31: "Balancete mensal", 32: "Nota fiscal de serviço"},
                    )
                    view.select_tab("sent")
                    view.sent_list.setCurrentRow(0)
                else:
                    view.select_tab("history")
                target = output / f"{theme}-{scenario}.png"
                _render(app, view, target)
                view.close()
        database.close()
    print(f"Capturas Qt reais salvas em {output.resolve()}")


if __name__ == "__main__":
    main()
