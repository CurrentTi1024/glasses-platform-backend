using System.Security.Cryptography;
using System.Text.Json;
using System.Text;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Options;
using TGlasses.Platform.Adapters;

namespace TGlasses.Platform.Modules.Apps;

public sealed record AppRecord(string AppId, string AppName, string IconUrl, string EntryUrl,
    string MinBridgeVersion, string[] RequiredCapabilities, string Status, long Revision, string UpdatedAt);
public sealed record AppSummary(string AppId, string AppName, string IconUrl, string MinBridgeVersion, string[] RequiredCapabilities);
public sealed record MineResponse(AppSummary[] Apps);
public sealed record LaunchRequest(string? AppId, string? AppVersion, string? BridgeVersion, string? DeviceId = null);
public sealed record LaunchResponse(string EntryUrl, string[] GrantedCapabilities, string LaunchTicket, int ExpiresIn);

// SQLite is exclusively a durable local Development adapter. Transactional writes
// compare old revision and persist together; company database integration remains open.
public sealed class AppRegistry
{
    private readonly string _connectionString;
    private readonly TimeProvider _clock;

    public AppRegistry(IOptionsMonitor<DevelopmentFixtureOptions> options, IWebHostEnvironment environment, TimeProvider clock)
    {
        _clock = clock;
        var fixture = options.CurrentValue;
        var path = Path.GetFullPath(fixture.RegistryPath, environment.ContentRootPath);
        if (path == environment.ContentRootPath || Path.GetExtension(path) != ".sqlite")
            throw new InvalidOperationException("Development RegistryPath must be a local .sqlite file.");
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        _connectionString = new SqliteConnectionStringBuilder
        {
            DataSource = path, Pooling = false, DefaultTimeout = 10
        }.ToString();
        using var connection = Open();
        using var tx = connection.BeginTransaction(deferred: false);
        using (var command = Command(connection, tx, """
            CREATE TABLE IF NOT EXISTS apps(
              app_id TEXT PRIMARY KEY, app_name TEXT NOT NULL, icon_url TEXT NOT NULL,
              entry_url TEXT NOT NULL, min_bridge_version TEXT NOT NULL,
              capabilities TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('DRAFT','PUBLISHED')),
              revision INTEGER NOT NULL CHECK(revision BETWEEN 1 AND 9007199254740991),
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS registry_meta(id INTEGER PRIMARY KEY CHECK(id = 1));
            """)) command.ExecuteNonQuery();
        using (var seed = Command(connection, tx, "INSERT OR IGNORE INTO registry_meta(id) VALUES(1);"))
        {
            if (seed.ExecuteNonQuery() == 1 && fixture.SeedKnowledge)
                Insert(connection, tx, Seed(fixture));
        }
        tx.Commit();
    }

    public AppRecord[] List()
    {
        using var connection = Open();
        using var command = Command(connection, null, "SELECT * FROM apps ORDER BY app_id;");
        using var reader = command.ExecuteReader();
        List<AppRecord> rows = [];
        while (reader.Read()) rows.Add(Read(reader));
        return rows.ToArray();
    }

    public AppRecord? Find(string id)
    {
        using var connection = Open();
        return Find(connection, null, id);
    }

    public AppRecord Create(AppRecord data)
    {
        using var connection = Open();
        using var tx = connection.BeginTransaction(deferred: false);
        if (Find(connection, tx, data.AppId) is not null) throw new RegistryDuplicateException();
        var row = data with { Status = "DRAFT", Revision = 1, UpdatedAt = Timestamp() };
        Insert(connection, tx, row);
        tx.Commit();
        return row;
    }

    public AppRecord Change(string id, long expectedRevision, Func<AppRecord, AppRecord?> change)
    {
        using var connection = Open();
        using var tx = connection.BeginTransaction(deferred: false);
        var current = Find(connection, tx, id) ?? throw new RegistryMissingException();
        if (current.Revision != expectedRevision) throw new RegistryRevisionException();
        var next = change(current);
        if (next is null)
        {
            tx.Commit();
            return current; // no-op keeps timestamp/revision
        }
        if (current.Revision >= 9_007_199_254_740_991L) throw new InvalidOperationException("Revision exhausted.");
        next = next with { Revision = current.Revision + 1, UpdatedAt = Timestamp() };
        using var command = Command(connection, tx, """
            UPDATE apps SET app_name=$name, icon_url=$icon, entry_url=$entry, min_bridge_version=$bridge,
              capabilities=$capabilities, status=$status, revision=$revision, updated_at=$updated
            WHERE app_id=$id AND revision=$expected;
            """);
        Parameters(command, next);
        command.Parameters.AddWithValue("$expected", expectedRevision);
        if (command.ExecuteNonQuery() != 1) throw new RegistryRevisionException();
        tx.Commit();
        return next;
    }

    public static AppSummary Summary(AppRecord row) =>
        new(row.AppId, row.AppName, row.IconUrl, row.MinBridgeVersion, row.RequiredCapabilities);
    public static LaunchResponse Launch(AppRecord row) =>
        new(row.EntryUrl, row.RequiredCapabilities, RandomNumberGenerator.GetHexString(64), 60);

    private AppRecord Seed(DevelopmentFixtureOptions fixture)
    {
        if (!AppPolicy.AppIdSyntax().IsMatch(fixture.AppId) ||
            string.IsNullOrWhiteSpace(fixture.AppName) || fixture.AppName.EnumerateRunes().Count() > 100 ||
            !AppPolicy.BridgeVersionSyntax().IsMatch(fixture.MinBridgeVersion) ||
            !AppPolicy.TrySafeUrl(fixture.IconUrl, out var icon) || !AppPolicy.TrySafeUrl(fixture.EntryUrl, out var entry) ||
            fixture.RequiredCapabilities.Length > 32 || fixture.RequiredCapabilities.Distinct(StringComparer.Ordinal).Count() != fixture.RequiredCapabilities.Length ||
            fixture.RequiredCapabilities.Any(cap => !AppPolicy.CapabilitySyntax().IsMatch(cap)))
            throw new InvalidOperationException("Invalid local seed application.");
        return new(fixture.AppId, fixture.AppName.Trim(), icon.AbsoluteUri, entry.AbsoluteUri,
            fixture.MinBridgeVersion, fixture.RequiredCapabilities.Order(StringComparer.Ordinal).ToArray(),
            fixture.AppEnabled ? "PUBLISHED" : "DRAFT", 1, Timestamp());
    }
    private string Timestamp() => _clock.GetUtcNow().UtcDateTime.ToString("O");
    private SqliteConnection Open()
    {
        var connection = new SqliteConnection(_connectionString);
        try { connection.Open(); return connection; }
        catch { connection.Dispose(); throw; }
    }
    private static SqliteCommand Command(SqliteConnection connection, SqliteTransaction? tx, string sql)
    {
        var command = connection.CreateCommand(); command.Transaction = tx; command.CommandText = sql; return command;
    }
    private static AppRecord? Find(SqliteConnection connection, SqliteTransaction? tx, string id)
    {
        using var command = Command(connection, tx, "SELECT * FROM apps WHERE app_id=$id;");
        command.Parameters.AddWithValue("$id", id);
        using var reader = command.ExecuteReader();
        return reader.Read() ? Read(reader) : null;
    }
    private static AppRecord Read(SqliteDataReader reader) =>
        new(reader.GetString(0), reader.GetString(1), reader.GetString(2), reader.GetString(3), reader.GetString(4),
            JsonSerializer.Deserialize<string[]>(reader.GetString(5)) ?? throw new InvalidOperationException("Invalid stored capabilities."),
            reader.GetString(6), reader.GetInt64(7), reader.GetString(8));
    private static void Insert(SqliteConnection connection, SqliteTransaction tx, AppRecord row)
    {
        using var command = Command(connection, tx, """
            INSERT INTO apps(app_id,app_name,icon_url,entry_url,min_bridge_version,capabilities,status,revision,updated_at)
            VALUES($id,$name,$icon,$entry,$bridge,$capabilities,$status,$revision,$updated);
            """);
        Parameters(command, row); command.ExecuteNonQuery();
    }
    private static void Parameters(SqliteCommand command, AppRecord row)
    {
        command.Parameters.AddWithValue("$id", row.AppId);
        command.Parameters.AddWithValue("$name", row.AppName);
        command.Parameters.AddWithValue("$icon", row.IconUrl);
        command.Parameters.AddWithValue("$entry", row.EntryUrl);
        command.Parameters.AddWithValue("$bridge", row.MinBridgeVersion);
        command.Parameters.AddWithValue("$capabilities", JsonSerializer.Serialize(row.RequiredCapabilities));
        command.Parameters.AddWithValue("$status", row.Status);
        command.Parameters.AddWithValue("$revision", row.Revision);
        command.Parameters.AddWithValue("$updated", row.UpdatedAt);
    }
}

public sealed class RegistryMissingException : Exception;
public sealed class RegistryDuplicateException : Exception;
public sealed class RegistryRevisionException : Exception;
