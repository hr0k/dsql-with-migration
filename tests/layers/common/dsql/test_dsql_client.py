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


class OccError(psycopg.Error):
    """DSQL独自のOCCエラー（OC000）を模した例外"""

    sqlstate = "OC000"


def _patch_settings(mocker, mock_env, mock_const, endpoint=None):
    mocker.patch(
        "dsql.dsql_client.env",
        DSQL_CLUSTER_ENDPOINT=endpoint or mock_env.DSQL_CLUSTER_ENDPOINT,
        AWS_REGION=mock_env.AWS_REGION,
    )
    mocker.patch(
        "dsql.dsql_client.const",
        DB_NAME=mock_const.DB_NAME,
        DB_USER=mock_const.DB_USER,
        DB_TOKEN_EXPIRY_SECONDS=mock_const.DB_TOKEN_EXPIRY_SECONDS,
        DB_SSL_MODE=mock_const.DB_SSL_MODE,
    )


class TestGetDsqlConnection:
    """Tests for get_dsql_connection function"""

    def test_connection_uses_dsql_connector(self, mocker, mock_env, mock_const):
        """Test connection is created via aurora_dsql_psycopg.connect"""
        # Arrange
        _patch_settings(mocker, mock_env, mock_const)
        mock_conn = mocker.MagicMock()
        mock_connect = mocker.patch("dsql.dsql_client.dsql_connector.connect", return_value=mock_conn)

        # Act
        from dsql.dsql_client import get_dsql_connection

        result = get_dsql_connection()

        # Assert
        assert result == mock_conn
        mock_connect.assert_called_once_with(
            host="test-cluster.dsql.us-east-1.on.aws",
            region="us-east-1",
            dbname="postgres",
            user="admin",
            token_duration_secs=900,
            sslmode="require",
            autocommit=False,
        )

    def test_arguments_override_environment(self, mocker, mock_env, mock_const):
        """引数で渡した接続先とリージョンを環境変数より優先する（マイグレーションの CLI が別の環境を指すため）"""
        _patch_settings(mocker, mock_env, mock_const)
        mock_connect = mocker.patch("dsql.dsql_client.dsql_connector.connect")

        from dsql.dsql_client import get_dsql_connection

        get_dsql_connection(endpoint="other.dsql.ap-northeast-1.on.aws", region="ap-northeast-1")

        assert mock_connect.call_args.kwargs["host"] == "other.dsql.ap-northeast-1.on.aws"
        assert mock_connect.call_args.kwargs["region"] == "ap-northeast-1"

    def test_connection_with_endpoint_containing_port(self, mocker, mock_env, mock_const):
        """Test connection handles endpoint with port correctly"""
        # Arrange
        _patch_settings(mocker, mock_env, mock_const, endpoint="test-cluster.dsql.us-east-1.on.aws:5432")
        mock_connect = mocker.patch("dsql.dsql_client.dsql_connector.connect", return_value=mocker.MagicMock())

        # Act
        from dsql.dsql_client import get_dsql_connection

        get_dsql_connection()

        # Assert
        assert mock_connect.call_args.kwargs["host"] == "test-cluster.dsql.us-east-1.on.aws"

    def test_connection_error_masks_token(self, mocker, mock_env, mock_const):
        """Test token in psycopg error message is masked"""
        # Arrange
        _patch_settings(mocker, mock_env, mock_const)
        mocker.patch(
            "dsql.dsql_client.dsql_connector.connect",
            side_effect=psycopg.OperationalError("connection failed: password=secret-token host=x"),
        )

        # Act & Assert
        from dsql.dsql_client import get_dsql_connection

        with pytest.raises(psycopg.OperationalError) as exc_info:
            get_dsql_connection()

        assert "secret-token" not in str(exc_info.value)
        assert "password=***" in str(exc_info.value)

    def test_token_generation_error_is_raised_as_is(self, mocker, mock_env, mock_const):
        """Test non-psycopg errors (e.g. token generation failure) are raised unchanged"""
        # Arrange
        _patch_settings(mocker, mock_env, mock_const)
        error = ValueError("Missing required parameters: region")
        mocker.patch("dsql.dsql_client.dsql_connector.connect", side_effect=error)

        # Act & Assert
        from dsql.dsql_client import get_dsql_connection

        with pytest.raises(ValueError) as exc_info:
            get_dsql_connection()

        assert exc_info.value is error


class TestIsRetryableError:
    """Tests for is_retryable_error function"""

    def test_operational_error_is_retryable(self):
        from dsql.dsql_client import is_retryable_error

        assert is_retryable_error(psycopg.OperationalError("Connection lost"))

    def test_occ_error_is_retryable(self):
        from dsql.dsql_client import is_retryable_error

        assert is_retryable_error(OccError("change conflicts with another transaction"))

    def test_other_errors_are_not_retryable(self):
        from dsql.dsql_client import is_retryable_error

        assert not is_retryable_error(psycopg.ProgrammingError("Syntax error"))
        assert not is_retryable_error(ValueError("other"))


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

    def test_execute_query_retries_on_occ_error(self, mocker):
        """Test execute_query retries on DSQL OCC error (OC000) and eventually succeeds"""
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
        mock_conn.commit.side_effect = [OccError("change conflicts with another transaction"), None]
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.dsql_client.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.dsql_client import execute_query

        result = execute_query("UPDATE users SET username = %s", ("new",), fetch_results=False)

        # Assert
        assert result is None
        assert mock_cursor.execute.call_count == 2
        assert mock_conn.commit.call_count == 2
        mock_conn.rollback.assert_called_once()
