from http import HTTPStatus
from typing import Any, Optional, Union

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.http_validation_error import HTTPValidationError
from ...models.stats_response import StatsResponse
from ...types import Response, Unset


def _get_kwargs(
    *,
    x_api_secret: Union[Unset, str] = "",
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(x_api_secret, Unset):
        headers["X-API-Secret"] = x_api_secret

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/keys",
    }

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Optional[Union[HTTPValidationError, StatsResponse]]:
    if response.status_code == 200:
        response_200 = StatsResponse.from_dict(response.json())

        return response_200
    if response.status_code == 422:
        response_422 = HTTPValidationError.from_dict(response.json())

        return response_422
    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Response[Union[HTTPValidationError, StatsResponse]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: Union[AuthenticatedClient, Client],
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[HTTPValidationError, StatsResponse]]:
    """List keys with statistics

     Runs the management script 'stats' command and returns peer statistics as a structured model.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[HTTPValidationError, StatsResponse]]
    """

    kwargs = _get_kwargs(
        x_api_secret=x_api_secret,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    *,
    client: Union[AuthenticatedClient, Client],
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[HTTPValidationError, StatsResponse]]:
    """List keys with statistics

     Runs the management script 'stats' command and returns peer statistics as a structured model.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[HTTPValidationError, StatsResponse]
    """

    return sync_detailed(
        client=client,
        x_api_secret=x_api_secret,
    ).parsed


async def asyncio_detailed(
    *,
    client: Union[AuthenticatedClient, Client],
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[HTTPValidationError, StatsResponse]]:
    """List keys with statistics

     Runs the management script 'stats' command and returns peer statistics as a structured model.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[HTTPValidationError, StatsResponse]]
    """

    kwargs = _get_kwargs(
        x_api_secret=x_api_secret,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    *,
    client: Union[AuthenticatedClient, Client],
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[HTTPValidationError, StatsResponse]]:
    """List keys with statistics

     Runs the management script 'stats' command and returns peer statistics as a structured model.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[HTTPValidationError, StatsResponse]
    """

    return (
        await asyncio_detailed(
            client=client,
            x_api_secret=x_api_secret,
        )
    ).parsed
