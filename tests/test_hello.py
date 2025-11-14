"""
Unit tests for hello route
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add src to path for imports
sys.path.insert(
    0, str(Path(__file__).parent.parent / "src" / "functions" / "api" / "web-api")
)


class TestHelloHandler:
    """Tests for hello endpoint handler"""

    def test_hello_success(self):
        """Test successful hello endpoint response"""
        # Import first
        import routes.hello

        with patch("routes.hello.get_dsql_connection") as mock_get_connection:
            # Arrange
            mock_conn = MagicMock()
            mock_cursor = MagicMock()
            mock_cursor.fetchone.return_value = ("PostgreSQL 16.1",)
            mock_conn.cursor.return_value = mock_cursor
            mock_get_connection.return_value = mock_conn

            # Act
            result = routes.hello.handler({}, {})

            # Assert
            assert result["statusCode"] == 200
            assert result["body"]["message"] == "Hello from DSQL!"
            assert "PostgreSQL" in result["body"]["database_version"]
            mock_cursor.execute.assert_called_once_with("SELECT version()")
            mock_cursor.close.assert_called_once()
            mock_conn.close.assert_called_once()

    def test_hello_connection_error(self):
        """Test hello endpoint handles connection errors"""
        # Import first
        import routes.hello

        with patch("routes.hello.get_dsql_connection") as mock_get_connection:
            # Arrange
            mock_get_connection.side_effect = Exception("Connection failed")

            # Act
            result = routes.hello.handler({}, {})

            # Assert
            assert result["statusCode"] == 500
            assert "Failed to connect to DSQL" in result["body"]["message"]
            assert "Connection failed" in result["body"]["error"]

    def test_hello_query_error(self):
        """Test hello endpoint handles query errors"""
        # Import first
        import routes.hello

        with patch("routes.hello.get_dsql_connection") as mock_get_connection:
            # Arrange
            mock_conn = MagicMock()
            mock_cursor = MagicMock()
            mock_cursor.execute.side_effect = Exception("Query failed")
            mock_conn.cursor.return_value = mock_cursor
            mock_get_connection.return_value = mock_conn

            # Act
            result = routes.hello.handler({}, {})

            # Assert
            assert result["statusCode"] == 500
            assert "Failed to connect to DSQL" in result["body"]["message"]
