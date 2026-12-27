namespace TGlasses.Platform.Api;

// HTTP 200 is the business envelope. Transport/authorization failures retain HTTP status.
public static class ApiResult
{
    public static IResult Ok<T>(T data) => Results.Json(new Envelope<T>(0, "success", data));
    public static IResult Fail(int code, string message, int status = 200) =>
        Results.Json(new Envelope<object?>(code, message, null), statusCode: status);
    public static IResult Unavailable() => Results.StatusCode(StatusCodes.Status503ServiceUnavailable);

    private sealed record Envelope<T>(int Code, string Message, T Data);
}
