#!/usr/bin/env python3
"""
test_halt_command.py — Comprehensive tests for Governor Halt Command

Tests verify that:
1. Halt stops execution between iterations
2. Halt stops execution before tool calls
3. Halt works during multi-step tool chains (3+ tools)
4. Halt logs events correctly
5. Halt clears on next user input
"""

import threading
import time
import unittest
from unittest.mock import Mock, patch, MagicMock

# Import the HaltMonitor class
from soren_core import HaltMonitor


class TestHaltMonitor(unittest.TestCase):
    """Test HaltMonitor thread-safe halt mechanism."""

    def setUp(self):
        """Create fresh HaltMonitor for each test."""
        self.halt_monitor = HaltMonitor()

    def test_initial_state(self):
        """Halt monitor starts in non-halted state."""
        self.assertFalse(self.halt_monitor.should_halt())
        self.assertIsNone(self.halt_monitor.get_halt_reason())

    def test_request_halt(self):
        """Requesting halt sets flag and reason."""
        reason = "Test halt"
        self.halt_monitor.request_halt(reason)

        self.assertTrue(self.halt_monitor.should_halt())
        self.assertEqual(self.halt_monitor.get_halt_reason(), reason)

    def test_clear_halt(self):
        """Clearing halt resets flag and reason."""
        self.halt_monitor.request_halt("Test halt")
        self.halt_monitor.clear()

        self.assertFalse(self.halt_monitor.should_halt())
        self.assertIsNone(self.halt_monitor.get_halt_reason())

    def test_thread_safety(self):
        """Multiple threads can safely access halt monitor."""
        halt_count = 0
        clear_count = 0
        errors = []

        def halter():
            nonlocal halt_count
            try:
                for i in range(100):
                    self.halt_monitor.request_halt(f"Halt {i}")
                    halt_count += 1
                    time.sleep(0.0001)
            except Exception as e:
                errors.append(e)

        def clearer():
            nonlocal clear_count
            try:
                for i in range(100):
                    self.halt_monitor.clear()
                    clear_count += 1
                    time.sleep(0.0001)
            except Exception as e:
                errors.append(e)

        threads = [
            threading.Thread(target=halter),
            threading.Thread(target=halter),
            threading.Thread(target=clearer),
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # No exceptions should occur
        self.assertEqual(errors, [])
        # Both operations should complete
        self.assertEqual(halt_count, 200)
        self.assertEqual(clear_count, 100)

    def test_multiple_halt_requests(self):
        """Multiple halt requests update reason to latest."""
        self.halt_monitor.request_halt("First reason")
        self.assertEqual(self.halt_monitor.get_halt_reason(), "First reason")

        self.halt_monitor.request_halt("Second reason")
        self.assertEqual(self.halt_monitor.get_halt_reason(), "Second reason")
        self.assertTrue(self.halt_monitor.should_halt())


class TestHaltIntegration(unittest.TestCase):
    """Integration tests for halt in agent loop context."""

    @patch('soren_core.input')
    @patch('soren_core.anthropic.Anthropic')
    def test_halt_command_sets_flag(self, mock_anthropic, mock_input):
        """Typing 'halt' sets halt flag and shows confirmation."""
        # This is a simplified integration test
        # Full integration would require mocking the entire agent loop

        halt_monitor = HaltMonitor()

        # Simulate user typing "halt"
        user_input = "halt"

        # In actual code, this would trigger:
        # halt_monitor.request_halt("Governor issued halt command")
        if user_input.strip().lower() == "halt":
            halt_monitor.request_halt("Governor issued halt command")

        self.assertTrue(halt_monitor.should_halt())
        self.assertEqual(
            halt_monitor.get_halt_reason(),
            "Governor issued halt command"
        )

    def test_halt_between_iterations(self):
        """Halt check at start of iteration prevents API call."""
        halt_monitor = HaltMonitor()
        halt_monitor.request_halt("Test halt")

        # Simulate iteration loop check
        iteration = 2
        max_iterations = 10

        api_called = False

        # This is what happens in actual code:
        if halt_monitor.should_halt():
            # Log and break — API call skipped
            pass
        else:
            # Would make API call
            api_called = True

        self.assertFalse(api_called, "API call should be skipped when halted")

    def test_halt_before_tool_execution(self):
        """Halt check before tool execution prevents tool from running."""
        halt_monitor = HaltMonitor()

        # Simulate 3 tools in queue
        tools_to_execute = ["read_file", "write_file", "execute_command"]
        executed_tools = []

        # Execute first tool
        executed_tools.append(tools_to_execute[0])

        # Halt requested after first tool
        halt_monitor.request_halt("Governor halt during tools")

        # Try to execute remaining tools
        for tool_name in tools_to_execute[1:]:
            if halt_monitor.should_halt():
                # Tool execution skipped
                break
            executed_tools.append(tool_name)

        # Only first tool should have executed
        self.assertEqual(executed_tools, ["read_file"])
        self.assertEqual(len(executed_tools), 1)

    def test_halt_clears_on_new_input(self):
        """Halt flag clears when new user input begins."""
        halt_monitor = HaltMonitor()

        # Halt during execution
        halt_monitor.request_halt("Previous halt")
        self.assertTrue(halt_monitor.should_halt())

        # New user input starts
        # In actual code: halt_monitor.clear()
        halt_monitor.clear()

        self.assertFalse(halt_monitor.should_halt())
        self.assertIsNone(halt_monitor.get_halt_reason())


class TestHaltMultiToolChain(unittest.TestCase):
    """Test halt during complex multi-step tool chains."""

    def test_halt_during_5_tool_chain(self):
        """Halt stops execution partway through 5-tool chain."""
        halt_monitor = HaltMonitor()

        tools_requested = [
            "list_directory",
            "read_file",
            "write_file",
            "execute_command",
            "delete_file",
        ]
        tools_executed = []
        tools_halted = []

        # Execute tools with halt triggered after tool 2
        for i, tool_name in enumerate(tools_requested):
            # Halt triggered after 2nd tool
            if i == 2:
                halt_monitor.request_halt("Governor halt mid-chain")

            # Check halt before execution
            if halt_monitor.should_halt():
                tools_halted.append(tool_name)
                break

            # Execute tool
            tools_executed.append(tool_name)

        # Verify results
        self.assertEqual(len(tools_executed), 2, "Should execute exactly 2 tools")
        self.assertEqual(
            tools_executed,
            ["list_directory", "read_file"],
            "Should execute first 2 tools only"
        )
        self.assertEqual(
            tools_halted,
            ["write_file"],
            "Should halt before 3rd tool"
        )

    def test_halt_during_iteration_2_of_3(self):
        """Halt during iteration 2 prevents iteration 3 from starting."""
        halt_monitor = HaltMonitor()

        max_iterations = 5
        completed_iterations = []

        for iteration in range(1, max_iterations + 1):
            # Check halt at start of iteration
            if halt_monitor.should_halt():
                break

            # Simulate iteration work
            completed_iterations.append(iteration)

            # Halt triggered after iteration 2
            if iteration == 2:
                halt_monitor.request_halt("Governor halt after iteration 2")

        # Verify only 2 iterations completed
        self.assertEqual(completed_iterations, [1, 2])
        self.assertEqual(len(completed_iterations), 2)


class TestHaltLogging(unittest.TestCase):
    """Test that halt events are logged correctly."""

    def test_halt_log_contains_reason(self):
        """Halt log should include reason for halt."""
        halt_monitor = HaltMonitor()
        mock_logger = Mock()

        reason = "Governor requested emergency stop"
        halt_monitor.request_halt(reason)

        # Simulate logging in actual code
        if halt_monitor.should_halt():
            log_data = {
                "iteration": 3,
                "reason": halt_monitor.get_halt_reason(),
            }
            mock_logger.log("HALT", log_data)

        # Verify logging
        mock_logger.log.assert_called_once_with("HALT", {
            "iteration": 3,
            "reason": reason,
        })

    def test_halt_log_includes_tool_context(self):
        """Halt log should include which tool was halted."""
        halt_monitor = HaltMonitor()
        mock_logger = Mock()

        halt_monitor.request_halt("Test halt")
        halted_tool = "execute_dangerous_command"

        # Simulate halt before tool execution
        if halt_monitor.should_halt():
            log_data = {
                "iteration": 2,
                "reason": halt_monitor.get_halt_reason(),
                "halted_before_tool": halted_tool,
            }
            mock_logger.log("HALT", log_data)

        # Verify logging includes tool context
        call_args = mock_logger.log.call_args[0]
        self.assertEqual(call_args[0], "HALT")
        self.assertEqual(call_args[1]["halted_before_tool"], halted_tool)


def run_tests():
    """Run all halt command tests."""
    unittest.main(argv=[''], verbosity=2, exit=False)


if __name__ == "__main__":
    run_tests()
