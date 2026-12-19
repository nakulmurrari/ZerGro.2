import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.server import AgentRunRequest, MODEL, app, run_agent_workflow


def sample_request() -> AgentRunRequest:
    return AgentRunRequest(
        sales_data="Tomato: 100 kg sold yesterday",
        holiday="Sunday",
        weather="Rain",
        price="Rs.40/kg",
        product="Tomato",
        printed_expiry="2026-11-27",
        fridge_temp_c=4,
        storage_hours=12,
        batch_age_hours=24,
        inventory_data="Chennai: 80 kg surplus; Madurai: 0 kg",
        product_days_left=1,
        demand="High",
        sale_price_per_unit=40,
        from_store="Chennai",
        to_store="Madurai",
        distance_km=450,
        destination_demand="High; no stock available",
        transfer_qty=30,
        transport_cost=400,
        benefit_per_unit=30,
    )


class AgentWorkflowTests(unittest.TestCase):
    @patch(
        "backend.server.client.list",
        side_effect=ConnectionError("connection refused"),
    )
    def test_health_reports_unavailable_ollama_connection_with_cors(self, _list_models):
        response = TestClient(app).get(
            "/api/health",
            headers={"Origin": "https://zergro2.vercel.app"},
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("Unable to check Ollama", response.json()["detail"])
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://zergro2.vercel.app",
        )

    @patch("backend.server.client.list", return_value=SimpleNamespace(models=[]))
    def test_health_reports_when_model_is_not_installed(self, _list_models):
        response = TestClient(app).get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "model_missing",
                "model": MODEL,
                "model_available": False,
            },
        )

    @patch("backend.server.ask_llm", side_effect=[
        "120 kg, rain and Sunday increase demand",
        "Urgent; inspect before sale",
        "Chennai surplus; Madurai shortage",
        "30% off",
        "YES; Rs.500 net benefit",
        "TRANSFER",
    ])
    def test_runs_five_agents_then_sends_their_findings_to_boss(self, ask_llm):
        result = run_agent_workflow(sample_request())

        self.assertEqual(
            list(result["agents"]),
            ["forecast", "freshness", "inventory", "markdown", "transfer"],
        )
        self.assertEqual(result["final_decision"], "TRANSFER")
        self.assertEqual(ask_llm.call_count, 6)
        boss_prompt = ask_llm.call_args.args[0]
        self.assertIn("Chennai surplus; Madurai shortage", boss_prompt)
        self.assertIn("YES; Rs.500 net benefit", boss_prompt)
        transfer_prompt = ask_llm.call_args_list[4].args[0]
        self.assertIn("Distance: 450.0 km", transfer_prompt)
        self.assertIn("Destination demand: High; no stock available", transfer_prompt)

    @patch("backend.server.ask_llm", return_value="Recommendation")
    def test_includes_active_dashboard_context_in_agent_prompts(self, ask_llm):
        data = AgentRunRequest.model_validate({
            **sample_request().model_dump(),
            "workspace_context": "Waste Reports & CSV: 3 batches expiring soon",
        })

        run_agent_workflow(data)

        self.assertEqual(ask_llm.call_count, 6)
        for call in ask_llm.call_args_list:
            self.assertIn("Waste Reports & CSV", call.args[0])

    @patch(
        "backend.server.ask_llm",
        side_effect=[
            "120 kg, rain and Sunday increase demand",
            "Urgent; inspect before sale",
            "Chennai surplus; Madurai shortage",
            "30% off",
            "YES; Rs.500 net benefit",
            "TRANSFER",
        ],
    )
    def test_api_returns_all_agent_results_and_final_decision(self, ask_llm):
        response = TestClient(app).post(
            "/api/agents/run",
            json=sample_request().model_dump(),
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body["agents"]), {
            "forecast",
            "freshness",
            "inventory",
            "markdown",
            "transfer",
        })
        self.assertEqual(body["final_decision"], "TRANSFER")
        self.assertEqual(ask_llm.call_count, 6)

    @patch(
        "backend.server.ask_llm",
        side_effect=ConnectionError("connection refused"),
    )
    def test_agent_api_reports_unavailable_ollama_connection_with_cors(self, _ask_llm):
        response = TestClient(app).post(
            "/api/agents/run",
            json=sample_request().model_dump(),
            headers={"Origin": "https://zergro2.vercel.app"},
        )

        self.assertEqual(response.status_code, 502)
        self.assertIn("Unable to get a response from Ollama", response.json()["detail"])
        self.assertEqual(
            response.headers["access-control-allow-origin"],
            "https://zergro2.vercel.app",
        )


if __name__ == "__main__":
    unittest.main()
