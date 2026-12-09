"""
Unit tests for BrowserActionLoop (Autonomous Multi-Step Browser Agent).
"""

import unittest
from unittest.mock import MagicMock, patch
from src.bridge.browser_action_loop import BrowserActionLoop, ActionStepRecord


class TestBrowserActionLoop(unittest.TestCase):

    def setUp(self):
        self.agent = BrowserActionLoop(speed_mode="instant", hold_time=0.0)

    def tearDown(self):
        self.agent.close()

    def test_parse_task_intent_url_and_search(self):
        """Validates intent parsing for navigation, typing, and clicking."""
        prompt = "Open a new tab, go to wikipedia.org, search for Alan Turing, and click the first link"
        steps = self.agent.parse_task_intent(prompt)
        
        # Should detect:
        # 1. open_tab -> wikipedia.org
        # 2. wait_for_load
        # 3. type_into -> search term "Alan Turing"
        # 4. wait_for_load
        # 5. click -> "1"
        action_names = [s["action"] for s in steps]
        self.assertIn("open_tab", action_names)
        self.assertIn("type_into", action_names)
        self.assertIn("click", action_names)

        # Check URL
        open_step = next(s for s in steps if s["action"] == "open_tab")
        self.assertTrue("wikipedia.org" in open_step["url"])

        # Check search term
        type_step = next(s for s in steps if s["action"] == "type_into")
        self.assertEqual(type_step["text"], "Alan Turing")

        # Check click target
        click_step = next(s for s in steps if s["action"] == "click")
        self.assertEqual(click_step["target"], "1")

    def test_parse_task_intent_simple_navigation(self):
        """Validates navigation to Hacker News and click comments."""
        prompt = "Go to news.ycombinator.com and click on comments"
        steps = self.agent.parse_task_intent(prompt)
        action_names = [s["action"] for s in steps]
        self.assertIn("navigate", action_names)
        self.assertIn("click", action_names)

        click_step = next(s for s in steps if s["action"] == "click")
        self.assertEqual(click_step["target"], "comments")

    @patch.object(BrowserActionLoop, 'open_new_tab')
    @patch.object(BrowserActionLoop, 'wait_for_load')
    @patch.object(BrowserActionLoop, 'type_into')
    @patch.object(BrowserActionLoop, 'click')
    def test_run_autonomous_task_mocked(self, mock_click, mock_type, mock_wait, mock_open):
        """Validates sequential execution of synthesized plan."""
        mock_open.return_value = True
        mock_wait.return_value = True
        mock_type.return_value = {"status": "SUCCESS", "target": "search", "screen_coords": (500, 200)}
        
        mock_b_res = MagicMock()
        mock_b_res.status = "SUCCESS"
        mock_b_res.target_matched = "First Article"
        mock_b_res.screen_coordinates = (600, 300)
        mock_click.return_value = mock_b_res

        prompt = "Open a new tab, go to en.wikipedia.org, search for Computer, and click the first link"
        records = self.agent.run_autonomous_task(prompt)

        self.assertTrue(len(records) >= 3)
        mock_open.assert_called_once()
        mock_type.assert_called_once()
        mock_click.assert_called_once()
        self.assertTrue(all(r.status == "SUCCESS" for r in records))


if __name__ == "__main__":
    unittest.main()
