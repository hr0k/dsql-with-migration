import routes.hello


class TestHelloHandler:
    """Tests for hello endpoint handler"""

    def test_hello_success(self, mocker):
        """Test successful hello endpoint response"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = ("PostgreSQL 16.1",)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("routes.hello.get_dsql_connection", return_value=mock_conn)

        # Act
        result = routes.hello.handler({}, {})

        # Assert
        assert result["statusCode"] == 200
        assert result["body"]["message"] == "Hello from DSQL!"
        assert "PostgreSQL" in result["body"]["database_version"]
        mock_cursor.execute.assert_called_once_with("SELECT version()")

    def test_hello_connection_error(self, mocker):
        """Test hello endpoint handles connection errors"""
        # Arrange
        mocker.patch("routes.hello.get_dsql_connection", side_effect=Exception("Connection failed"))

        # Act
        result = routes.hello.handler({}, {})

        # Assert
        assert result["statusCode"] == 500
        assert "Failed to connect to DSQL" in result["body"]["message"]
        assert "Connection failed" in result["body"]["error"]

    def test_hello_query_error(self, mocker):
        """Test hello endpoint handles query errors"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.execute.side_effect = Exception("Query failed")
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("routes.hello.get_dsql_connection", return_value=mock_conn)

        # Act
        result = routes.hello.handler({}, {})

        # Assert
        assert result["statusCode"] == 500
        assert "Failed to connect to DSQL" in result["body"]["message"]
