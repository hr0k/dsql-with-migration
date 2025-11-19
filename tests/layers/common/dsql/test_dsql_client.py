import psycopg
import pytest


@pytest.fixture
def mock_env(mocker):
    """Mock env settings for tests"""
    mock = mocker.MagicMock()
    mock.DSQL_CLUSTER_ENDPOINT = "test-cluster.dsql.us-east-1.on.aws"
    mock.AWS_REGION = "us-east-1"
    return mock


@pytest.fixture
def mock_const(mocker):
    """Mock const settings for tests"""
    mock = mocker.MagicMock()
    mock.DB_NAME = "postgres"
    mock.DB_USER = "admin"
    mock.DB_TOKEN_EXPIRY_SECONDS = 900
    mock.DB_SSL_MODE = "require"
    return mock


class TestGetDsqlConnection:
    """Tests for get_dsql_connection function"""

    def test_connection_with_valid_credentials(self, mocker, mock_env, mock_const):
        """Test successful connection with valid credentials"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.env", DSQL_CLUSTER_ENDPOINT=mock_env.DSQL_CLUSTER_ENDPOINT, AWS_REGION=mock_env.AWS_REGION
        )
        mocker.patch(
            "dsql.dsql_client.const",
            DB_NAME=mock_const.DB_NAME,
            DB_USER=mock_const.DB_USER,
            DB_TOKEN_EXPIRY_SECONDS=mock_const.DB_TOKEN_EXPIRY_SECONDS,
            DB_SSL_MODE=mock_const.DB_SSL_MODE,
        )

        mock_client_instance = mocker.MagicMock()
        mock_client_instance.generate_db_connect_admin_auth_token.return_value = "test_token"
        mock_boto3_client = mocker.patch("dsql.dsql_client.boto3.client", return_value=mock_client_instance)

        mock_conn = mocker.MagicMock()
        mock_psycopg_connect = mocker.patch("dsql.dsql_client.psycopg.connect", return_value=mock_conn)

        # Act
        from dsql.dsql_client import get_dsql_connection

        result = get_dsql_connection()

        # Assert
        assert result == mock_conn
        mock_boto3_client.assert_called_once_with("dsql", region_name="us-east-1")
        mock_client_instance.generate_db_connect_admin_auth_token.assert_called_once_with(
            Hostname="test-cluster.dsql.us-east-1.on.aws",
            Region="us-east-1",
            ExpiresIn=900,
        )
        mock_psycopg_connect.assert_called_once_with(
            host="test-cluster.dsql.us-east-1.on.aws",
            dbname="postgres",
            user="admin",
            password="test_token",
            sslmode="require",
            autocommit=False,
        )

    def test_connection_with_endpoint_containing_port(self, mocker, mock_env, mock_const):
        """Test connection handles endpoint with port correctly"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.env",
            DSQL_CLUSTER_ENDPOINT="test-cluster.dsql.us-east-1.on.aws:5432",
            AWS_REGION=mock_env.AWS_REGION,
        )
        mocker.patch(
            "dsql.dsql_client.const",
            DB_NAME=mock_const.DB_NAME,
            DB_USER=mock_const.DB_USER,
            DB_TOKEN_EXPIRY_SECONDS=mock_const.DB_TOKEN_EXPIRY_SECONDS,
            DB_SSL_MODE=mock_const.DB_SSL_MODE,
        )

        mock_client_instance = mocker.MagicMock()
        mock_client_instance.generate_db_connect_admin_auth_token.return_value = "test_token"
        mocker.patch("dsql.dsql_client.boto3.client", return_value=mock_client_instance)

        mock_conn = mocker.MagicMock()
        mocker.patch("dsql.dsql_client.psycopg.connect", return_value=mock_conn)

        # Act
        from dsql.dsql_client import get_dsql_connection

        get_dsql_connection()

        # Assert
        mock_client_instance.generate_db_connect_admin_auth_token.assert_called_once_with(
            Hostname="test-cluster.dsql.us-east-1.on.aws",
            Region="us-east-1",
            ExpiresIn=900,
        )


class TestExecuteQuery:
    """Tests for execute_query function"""

    def test_execute_query_with_fetch_results(self, mocker):
        """Test execute_query returns results when fetch_results=True"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchall.return_value = [("user1", "user1@example.com")]
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.dsql_client import execute_query

        result = execute_query("SELECT * FROM users")

        # Assert
        assert result == [("user1", "user1@example.com")]
        mock_cursor.execute.assert_called_once_with("SELECT * FROM users")
        mock_cursor.fetchall.assert_called_once()

    def test_execute_query_without_fetch_results(self, mocker):
        """Test execute_query commits when fetch_results=False"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.dsql_client import execute_query

        result = execute_query(
            "INSERT INTO users (id, username) VALUES (%s, %s)",
            ("123", "test_user"),
            fetch_results=False,
        )

        # Assert
        assert result is None
        mock_cursor.execute.assert_called_once_with(
            "INSERT INTO users (id, username) VALUES (%s, %s)", ("123", "test_user")
        )
        mock_conn.commit.assert_called_once()

    def test_execute_query_rollback_on_error(self, mocker):
        """Test execute_query rolls back on error"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.execute.side_effect = Exception("Database error")
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act & Assert
        from dsql.dsql_client import execute_query

        with pytest.raises(Exception, match="Database error"):
            execute_query("SELECT * FROM users")

        mock_conn.rollback.assert_called_once()


class TestExecuteQueryRetry:
    """Tests for execute_query retry functionality"""

    def test_execute_query_retries_on_operational_error(self, mocker):
        """Test execute_query retries on OperationalError and eventually succeeds"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.const",
            QUERY_RETRY_ATTEMPTS=3,
            QUERY_RETRY_MIN_WAIT=1,
            QUERY_RETRY_MAX_WAIT=10,
            QUERY_RETRY_MULTIPLIER=2,
        )

        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()

        # First 2 attempts fail with OperationalError, 3rd succeeds
        mock_cursor.execute.side_effect = [
            psycopg.OperationalError("Connection lost"),
            psycopg.OperationalError("Connection lost"),
            None,  # 3rd attempt succeeds
        ]
        mock_cursor.fetchall.return_value = [("user1", "user1@example.com")]
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.dsql_client import execute_query

        result = execute_query("SELECT * FROM users")

        # Assert
        assert result == [("user1", "user1@example.com")]
        assert mock_cursor.execute.call_count == 3
        assert mock_conn.rollback.call_count == 2  # Rollback on first 2 failures

    def test_execute_query_no_retry_on_integrity_error(self, mocker):
        """Test execute_query does not retry on IntegrityError"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.const",
            QUERY_RETRY_ATTEMPTS=3,
            QUERY_RETRY_MIN_WAIT=1,
            QUERY_RETRY_MAX_WAIT=10,
            QUERY_RETRY_MULTIPLIER=2,
        )

        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.execute.side_effect = psycopg.IntegrityError("Unique constraint violation")
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act & Assert
        from dsql.dsql_client import execute_query

        with pytest.raises(psycopg.IntegrityError):
            execute_query("INSERT INTO users VALUES (1, 'test')", fetch_results=False)

        # Should fail immediately without retry
        assert mock_cursor.execute.call_count == 1
        mock_conn.rollback.assert_called_once()

    def test_execute_query_no_retry_on_programming_error(self, mocker):
        """Test execute_query does not retry on ProgrammingError"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.const",
            QUERY_RETRY_ATTEMPTS=3,
            QUERY_RETRY_MIN_WAIT=1,
            QUERY_RETRY_MAX_WAIT=10,
            QUERY_RETRY_MULTIPLIER=2,
        )

        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.execute.side_effect = psycopg.ProgrammingError("Syntax error")
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act & Assert
        from dsql.dsql_client import execute_query

        with pytest.raises(psycopg.ProgrammingError):
            execute_query("INVALID SQL")

        # Should fail immediately without retry
        assert mock_cursor.execute.call_count == 1
        mock_conn.rollback.assert_called_once()

    def test_execute_query_max_retries_exceeded(self, mocker):
        """Test execute_query fails after max retries exceeded"""
        # Arrange
        mocker.patch(
            "dsql.dsql_client.const",
            QUERY_RETRY_ATTEMPTS=3,
            QUERY_RETRY_MIN_WAIT=1,
            QUERY_RETRY_MAX_WAIT=10,
            QUERY_RETRY_MULTIPLIER=2,
        )

        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        # All attempts fail with OperationalError
        mock_cursor.execute.side_effect = psycopg.OperationalError("Connection lost")
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act & Assert
        from dsql.dsql_client import execute_query

        with pytest.raises(psycopg.OperationalError):
            execute_query("SELECT * FROM users")

        # Should try 3 times (max retries)
        assert mock_cursor.execute.call_count == 3
        assert mock_conn.rollback.call_count == 3
