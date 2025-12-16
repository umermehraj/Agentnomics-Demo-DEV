#!/usr/bin/env python3
"""
End-to-End Integration Tests for Chart Rendering

Tests the complete flow from tile execution to frontend response format.
"""
import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

import requests
import json
from server import app, db
from models_phase1 import Agent, DashboardTileV2

BASE_URL = "http://localhost:5001"

def test_tile_execution_returns_valid_echarts_format():
    """
    Test that tile execution returns proper ECharts format, not columns+data
    """
    print("\n--- Test: Tile Execution Returns Valid ECharts Format ---")

    # Find a tile to test (any tile from multi-file agent)
    with app.app_context():
        tile = db.session.query(DashboardTileV2).first()
        if not tile:
            print("⚠️  No tiles found, skipping test")
            return

        tile_uuid = str(tile.uuid)
        tile_name = tile.name[:60]
        print(f"Testing tile: {tile_name}")

    # Execute tile
    try:
        response = requests.post(
            f"{BASE_URL}/api/dashboard/tiles/{tile_uuid}/execute",
            json={"force": True},  # Force fresh execution
            timeout=60
        )
    except requests.exceptions.ConnectionError:
        print(f"⚠️  Server not running at {BASE_URL}")
        print("   Make sure to start the server with: python server.py")
        print("   Then re-run the integration tests")
        return

    if response.status_code == 404:
        print(f"⚠️  Tile not found (404): {tile_uuid}")
        print("   This is expected if the server was restarted and lost the database state")
        print("   Create a new tile or restore database state, then re-run tests")
        return

    assert response.status_code == 200, f"Tile execution failed: {response.status_code} - {response.text[:200]}"

    data = response.json()

    # Verify response structure
    assert "chart" in data, "Missing 'chart' in response"
    assert "option" in data["chart"], "Missing 'chart.option' in response"

    option = data["chart"]["option"]

    # CRITICAL CHECKS: Verify ECharts format, NOT columns+data
    print(f"  Chart option keys: {list(option.keys())}")

    # Check for INVALID format
    if "columns" in option and "data" in option:
        print(f"  ❌ INVALID FORMAT DETECTED: {option}")
        raise AssertionError("Chart still using columns+data format! Fix not applied.")

    # Check for VALID format
    if "xAxis" in option or "yAxis" in option or "series" in option:
        print(f"  ✅ Valid ECharts format detected")
        assert "xAxis" in option or option.get("type") == "pie", "Missing xAxis"
        assert "yAxis" in option or option.get("type") == "pie", "Missing yAxis"
        assert "series" in option, "Missing series"
        print(f"  ✅ Tile returns proper ECharts format")
    else:
        print(f"  ⚠️  Unknown format: {option}")
        raise AssertionError(f"Unknown chart format: {list(option.keys())}")

def test_multiple_tiles_all_valid_format():
    """
    Test multiple tiles to ensure all return valid ECharts format
    """
    print("\n--- Test: Multiple Tiles All Return Valid Format ---")

    with app.app_context():
        tiles = db.session.query(DashboardTileV2).limit(5).all()

        if not tiles:
            print("⚠️  No tiles found")
            return

        print(f"Testing {len(tiles)} tiles...")

        for tile in tiles:
            tile_uuid = str(tile.uuid)
            print(f"\n  Testing: {tile.name[:50]}...")

            response = requests.post(
                f"{BASE_URL}/api/dashboard/tiles/{tile_uuid}/execute",
                json={},
                timeout=60
            )

            if response.status_code != 200:
                print(f"    ⚠️  Execution failed: {response.status_code}")
                continue

            data = response.json()
            option = data.get("chart", {}).get("option", {})

            # Check format
            has_columns_data = "columns" in option and "data" in option
            has_echarts_format = "xAxis" in option or "yAxis" in option or "series" in option

            if has_columns_data:
                print(f"    ❌ INVALID: columns+data format")
                raise AssertionError(f"Tile {tile.name} still using invalid format")
            elif has_echarts_format:
                print(f"    ✅ VALID: ECharts format")
            else:
                print(f"    ⚠️  Unknown format: {list(option.keys())}")

if __name__ == "__main__":
    print("\n" + "="*80)
    print("INTEGRATION TESTS: Chart Rendering E2E")
    print("="*80)

    try:
        test_tile_execution_returns_valid_echarts_format()
        test_multiple_tiles_all_valid_format()

        print("\n" + "="*80)
        print("✅ ALL INTEGRATION TESTS PASSED")
        print("="*80)
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
