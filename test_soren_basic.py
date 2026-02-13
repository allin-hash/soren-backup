#!/usr/bin/env python3
"""
Basic smoke test for Soren 2.0
Tests that the system initializes correctly and can run basic operations.
"""

import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_imports():
    """Test that all modules can be imported."""
    print("[1/7] Testing imports...")
    try:
        import soren_config
        import soren_security
        import soren_tools
        import soren_trust
        import soren_persistence
        import soren_logging
        import soren_engine6
        import soren_core
        print("  ✓ All modules imported successfully")
        return True
    except ImportError as e:
        print(f"  ✗ Import failed: {e}")
        return False

def test_config():
    """Test configuration loading."""
    print("\n[2/7] Testing configuration...")
    from soren_config import build_config
    try:
        config = build_config([])
        errors = config.validate()
        if errors:
            print(f"  ✗ Configuration validation failed: {errors}")
            return False
        print(f"  ✓ Configuration loaded successfully")
        print(f"    - Model: {config.model}")
        print(f"    - Max tokens: {config.max_tokens}")
        print(f"    - Max iterations: {config.max_tool_iterations}")
        return True
    except Exception as e:
        print(f"  ✗ Configuration failed: {e}")
        return False

def test_security():
    """Test security validator."""
    print("\n[3/7] Testing security validator...")
    from soren_config import build_config
    from soren_security import SecurityValidator
    try:
        config = build_config([])
        security = SecurityValidator(config)

        # Test read validation
        test_file = os.path.abspath(__file__)
        is_valid, path, error = security.validate_read(test_file)
        if not is_valid:
            print(f"  ✗ Read validation failed: {error}")
            return False

        print("  ✓ Security validator working")
        return True
    except Exception as e:
        print(f"  ✗ Security test failed: {e}")
        return False

def test_trust_system():
    """Test trust system."""
    print("\n[4/7] Testing trust system...")
    from soren_config import build_config
    from soren_trust import TrustSystem
    try:
        config = build_config([])
        trust = TrustSystem(config)

        # Test recording outcomes
        trust.record_success("read_file")
        trust.record_success("read_file")
        trust.record_success("read_file")

        confidence = trust.get_confidence("read_file")
        if confidence <= 0:
            print(f"  ✗ Trust system not updating confidence")
            return False

        print(f"  ✓ Trust system working (confidence: {confidence:.2f})")
        return True
    except Exception as e:
        print(f"  ✗ Trust test failed: {e}")
        return False

def test_logging():
    """Test logging system."""
    print("\n[5/7] Testing logging system...")
    from soren_config import build_config
    from soren_logging import SorenLogger
    import tempfile
    try:
        config = build_config([])
        with tempfile.TemporaryDirectory() as tmpdir:
            config.logs_dir = tmpdir
            logger = SorenLogger(config)

            logger.log("TEST_EVENT", {"message": "test"})

            # Check that log files were created - files are named with session_id from logger
            log_files = os.listdir(tmpdir)
            if len(log_files) == 0:
                print(f"  ✗ No log files created")
                return False

            print("  ✓ Logging system working")
            return True
    except Exception as e:
        print(f"  ✗ Logging test failed: {e}")
        return False

def test_tools():
    """Test tool registry and execution."""
    print("\n[6/7] Testing tool system...")
    from soren_config import build_config
    from soren_security import SecurityValidator
    from soren_trust import TrustSystem
    from soren_logging import SorenLogger
    from soren_tools import ToolExecutor
    import tempfile
    try:
        config = build_config([])

        with tempfile.TemporaryDirectory() as tmpdir:
            config.logs_dir = tmpdir
            security = SecurityValidator(config)
            trust = TrustSystem(config)
            logger = SorenLogger(config)
            tools = ToolExecutor(config, security, trust, logger)

            # Test get_current_time
            result, is_error = tools.execute("get_current_time", {}, iteration=1, max_iterations=10)
            if is_error:
                print(f"  ✗ Tool execution failed: {result}")
                return False

            print(f"  ✓ Tool system working")
            return True
    except Exception as e:
        print(f"  ✗ Tool test failed: {e}")
        return False

def test_persistence():
    """Test conversation persistence."""
    print("\n[7/7] Testing persistence system...")
    from soren_config import build_config
    from soren_persistence import ConversationStore
    import tempfile
    try:
        config = build_config([])

        with tempfile.TemporaryDirectory() as tmpdir:
            config.conversations_dir = tmpdir
            store = ConversationStore(config)

            # Test saving
            test_conversation = [
                {"role": "user", "content": "test"},
                {"role": "assistant", "content": "response"}
            ]
            test_metadata = {"test": "metadata"}

            filepath = store.save("test-session", test_conversation, test_metadata)

            if not os.path.exists(filepath):
                print(f"  ✗ Conversation file not created")
                return False

            # Test loading by ID
            loaded = store.load_by_id("test-session")
            if loaded is None:
                print(f"  ✗ Failed to load conversation")
                return False

            print(f"  ✓ Persistence system working")
            return True
    except Exception as e:
        print(f"  ✗ Persistence test failed: {e}")
        return False

def main():
    """Run all tests."""
    print("=" * 70)
    print("Soren 2.0 Basic Smoke Test")
    print("=" * 70)

    tests = [
        test_imports,
        test_config,
        test_security,
        test_trust_system,
        test_logging,
        test_tools,
        test_persistence,
    ]

    results = []
    for test in tests:
        try:
            results.append(test())
        except Exception as e:
            print(f"  ✗ Unexpected error: {e}")
            results.append(False)

    print("\n" + "=" * 70)
    passed = sum(results)
    total = len(results)
    print(f"Results: {passed}/{total} tests passed")

    if passed == total:
        print("✓ All tests passed! Soren 2.0 is ready.")
        return 0
    else:
        print("✗ Some tests failed. Check output above.")
        return 1

if __name__ == '__main__':
    sys.exit(main())
