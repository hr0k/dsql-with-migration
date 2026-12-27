"""modules.connection（DSQL に接続できるまで待つ）のテスト"""

import pytest


@pytest.fixture
def connection(mocker):
    import modules.connection

    return modules.connection


@pytest.fixture
def sleep(mocker, connection):
    """time.sleep を止めて、待った秒数を記録する"""
    return mocker.patch.object(connection.time, "sleep")


class TestWaitForDsqlReady:
    def test_returns_on_first_success(self, connection, mocker, mock_conn, mock_cursor, sleep):
        """1 回目でつながれば SELECT 1 を実行して終わり、待たない"""
        get_conn = mocker.patch.object(connection, "get_dsql_connection", return_value=mock_conn)

        assert connection.wait_for_dsql_ready() is None

        get_conn.assert_called_once_with()
        mock_cursor.execute.assert_called_once_with("SELECT 1")
        mock_cursor.fetchone.assert_called_once()
        sleep.assert_not_called()

    def test_retries_with_exponential_backoff(self, connection, mocker, mock_conn, sleep):
        """失敗したら 0.25 秒から倍々に待ってやり直す（上限 3 秒）"""
        get_conn = mocker.patch.object(
            connection,
            "get_dsql_connection",
            side_effect=[Exception("e1"), Exception("e2"), Exception("e3"), Exception("e4"), mock_conn],
        )

        connection.wait_for_dsql_ready()

        assert get_conn.call_count == 5
        assert [c.args[0] for c in sleep.call_args_list] == [0.25, 0.5, 1.0, 2.0]

    def test_backoff_is_capped(self, connection, mocker, sleep):
        """待ち時間は MAX_BACKOFF_SECONDS（3 秒）で頭打ちになる"""
        mocker.patch.object(connection, "get_dsql_connection", side_effect=Exception("down"))

        with pytest.raises(RuntimeError):
            connection.wait_for_dsql_ready(max_attempts=8)

        assert [c.args[0] for c in sleep.call_args_list] == [0.25, 0.5, 1.0, 2.0, 3.0, 3.0, 3.0]

    def test_raises_after_max_attempts_with_masked_message(self, connection, mocker, sleep):
        """既定の 5 回すべて失敗したら、機密情報を伏せた最後のエラーを含む RuntimeError を出す"""
        last = ConnectionError("token X-Amz-Security-Token=abc123 expired")
        get_conn = mocker.patch.object(connection, "get_dsql_connection", side_effect=[Exception("e")] * 4 + [last])

        with pytest.raises(RuntimeError) as e:
            connection.wait_for_dsql_ready()

        assert str(e.value) == (
            "DSQL cluster not ready after 5 attempts. "
            "Last error: ConnectionError: token X-Amz-Security-Token=*** expired"
        )
        assert e.value.__cause__ is last
        assert get_conn.call_count == 5
        assert sleep.call_count == 4  # 最後の失敗の後は待たない

    def test_query_error_is_also_retried(self, connection, mocker, mock_conn, mock_cursor, sleep):
        """接続はできても SELECT 1 が失敗したらやり直す"""
        mocker.patch.object(connection, "get_dsql_connection", return_value=mock_conn)
        mock_cursor.execute.side_effect = [Exception("not ready"), None]

        connection.wait_for_dsql_ready()

        assert mock_cursor.execute.call_count == 2
        sleep.assert_called_once_with(0.25)

    def test_single_attempt_does_not_sleep(self, connection, mocker, sleep):
        """max_attempts=1 なら 1 回だけ試して、待たずにエラーにする"""
        get_conn = mocker.patch.object(connection, "get_dsql_connection", side_effect=Exception("down"))

        with pytest.raises(RuntimeError, match="after 1 attempts"):
            connection.wait_for_dsql_ready(max_attempts=1)

        get_conn.assert_called_once()
        sleep.assert_not_called()
