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
