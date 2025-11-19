import pytest


class TestTableExists:
    """Tests for table_exists function"""

    def test_table_exists_returns_true(self, mocker):
        """Test table_exists returns True when table exists"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (True,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import table_exists

        result = table_exists("users")

        # Assert
        assert result is True
        mock_cursor.execute.assert_called_once()
        assert "information_schema.tables" in mock_cursor.execute.call_args[0][0]

    def test_table_exists_returns_false(self, mocker):
        """Test table_exists returns False when table does not exist"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (False,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import table_exists

        result = table_exists("nonexistent_table")

        # Assert
        assert result is False


class TestColumnExists:
    """Tests for column_exists function"""

    def test_column_exists_returns_true(self, mocker):
        """Test column_exists returns True when column exists"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (True,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import column_exists

        result = column_exists("users", "email")

        # Assert
        assert result is True
        assert mock_cursor.execute.call_args[0][1] == ("users", "email")

    def test_column_exists_returns_false(self, mocker):
        """Test column_exists returns False when column does not exist"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (False,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import column_exists

        result = column_exists("users", "nonexistent_column")

        # Assert
        assert result is False


class TestGetTableList:
    """Tests for get_table_list function"""

    def test_get_table_list_returns_tables(self, mocker):
        """Test get_table_list returns list of tables"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchall.return_value = [("users",), ("posts",), ("comments",)]
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import get_table_list

        result = get_table_list()

        # Assert
        assert result == ["users", "posts", "comments"]
        assert mock_cursor.execute.call_args[0][1] == ("public",)


class TestGetColumnList:
    """Tests for get_column_list function"""

    def test_get_column_list_returns_columns(self, mocker):
        """Test get_column_list returns column information"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchall.return_value = [
            ("id", "integer", "NO", None),
            ("email", "character varying", "YES", None),
            ("created_at", "timestamp", "NO", "now()"),
        ]
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import get_column_list

        result = get_column_list("users")

        # Assert
        assert len(result) == 3
        assert result[0] == {"name": "id", "type": "integer", "nullable": False, "default": None}
        assert result[1] == {"name": "email", "type": "character varying", "nullable": True, "default": None}
        assert result[2] == {"name": "created_at", "type": "timestamp", "nullable": False, "default": "now()"}


class TestTruncateTable:
    """Tests for truncate_table function"""

    def test_truncate_table_executes_truncate(self, mocker):
        """Test truncate_table executes TRUNCATE statement"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import truncate_table

        truncate_table("test_table")

        # Assert
        mock_cursor.execute.assert_called_once()
        assert "TRUNCATE TABLE test_table" in mock_cursor.execute.call_args[0][0]
        mock_conn.commit.assert_called_once()

    def test_truncate_table_rejects_invalid_name(self):
        """Test truncate_table rejects invalid table names"""
        # Act & Assert
        from dsql.helpers import truncate_table

        with pytest.raises(ValueError, match="Invalid table name"):
            truncate_table("users; DROP TABLE important_data--")


class TestCountRows:
    """Tests for count_rows function"""

    def test_count_rows_without_where_clause(self, mocker):
        """Test count_rows without WHERE clause"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (42,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import count_rows

        result = count_rows("users")

        # Assert
        assert result == 42
        mock_cursor.execute.assert_called_once()
        assert "SELECT COUNT(*) FROM users" in mock_cursor.execute.call_args[0][0]

    def test_count_rows_with_where_clause(self, mocker):
        """Test count_rows with WHERE clause and params"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.fetchone.return_value = (10,)
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import count_rows

        result = count_rows("users", "status = %s", ("active",))

        # Assert
        assert result == 10
        mock_cursor.execute.assert_called_once()
        assert "WHERE status = %s" in mock_cursor.execute.call_args[0][0]
        assert mock_cursor.execute.call_args[0][1] == ("active",)

    def test_count_rows_requires_params_with_where_clause(self):
        """Test count_rows requires params when where_clause is provided"""
        # Act & Assert
        from dsql.helpers import count_rows

        with pytest.raises(ValueError, match="params must be provided"):
            count_rows("users", "status = 'active'")  # Missing params


class TestBatchInsert:
    """Tests for batch_insert function"""

    def test_batch_insert_single_batch(self, mocker):
        """Test batch_insert with single batch"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import batch_insert

        data = [("user1@example.com", "User 1"), ("user2@example.com", "User 2")]
        result = batch_insert("users", ["email", "name"], data, batch_size=10)

        # Assert
        assert result == 2
        assert mock_cursor.execute.call_count == 2
        mock_conn.commit.assert_called_once()

    def test_batch_insert_multiple_batches(self, mocker):
        """Test batch_insert with multiple batches"""
        # Arrange
        mock_conn = mocker.MagicMock()
        mock_cursor = mocker.MagicMock()
        mock_cursor.__enter__ = mocker.MagicMock(return_value=mock_cursor)
        mock_cursor.__exit__ = mocker.MagicMock(return_value=False)
        mock_conn.cursor.return_value = mock_cursor
        mock_conn.__enter__ = mocker.MagicMock(return_value=mock_conn)
        mock_conn.__exit__ = mocker.MagicMock(return_value=False)
        mocker.patch("dsql.helpers.get_dsql_connection", return_value=mock_conn)

        # Act
        from dsql.helpers import batch_insert

        data = [(f"user{i}@example.com", f"User {i}") for i in range(5)]
        result = batch_insert("users", ["email", "name"], data, batch_size=2)

        # Assert
        assert result == 5
        assert mock_cursor.execute.call_count == 5
        assert mock_conn.commit.call_count == 3  # 3 batches: 2+2+1

    def test_batch_insert_rejects_invalid_table_name(self):
        """Test batch_insert rejects invalid table names"""
        # Act & Assert
        from dsql.helpers import batch_insert

        with pytest.raises(ValueError, match="Invalid table name"):
            batch_insert("users; DROP TABLE", ["email"], [("test@example.com",)])

    def test_batch_insert_rejects_invalid_column_name(self):
        """Test batch_insert rejects invalid column names"""
        # Act & Assert
        from dsql.helpers import batch_insert

        with pytest.raises(ValueError, match="Invalid column name"):
            batch_insert("users", ["email; DROP TABLE users--"], [("test@example.com",)])
