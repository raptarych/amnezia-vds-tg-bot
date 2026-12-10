from http import HTTPStatus
from typing import Any, Optional, Union

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.error_response import ErrorResponse
from ...models.http_validation_error import HTTPValidationError
from ...types import Response, Unset


def _get_kwargs(
    *,
    x_api_secret: Union[Unset, str] = "",
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(x_api_secret, Unset):
        headers["X-API-Secret"] = x_api_secret

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/server/restart",
    }

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Optional[Union[Any, ErrorResponse, HTTPValidationError]]:
    if response.status_code == 200:
        response_200 = response.json()
        return response_200
    if response.status_code == 502:
        response_502 = ErrorResponse.from_dict(response.json())

        return response_502
    if response.status_code == 422:
        response_422 = HTTPValidationError.from_dict(response.json())

        return response_422
    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Response[Union[Any, ErrorResponse, HTTPValidationError]]:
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
) -> Response[Union[Any, ErrorResponse, HTTPValidationError]]:
    """Restart the service

     Runs the management script 'restart' command. Returns an empty 200 on success, otherwise an error
    DTO.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[Any, ErrorResponse, HTTPValidationError]]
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
) -> Optional[Union[Any, ErrorResponse, HTTPValidationError]]:
    """Restart the service

     Runs the management script 'restart' command. Returns an empty 200 on success, otherwise an error
    DTO.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[Any, ErrorResponse, HTTPValidationError]
    """

    return sync_detailed(
        client=client,
        x_api_secret=x_api_secret,
    ).parsed


async def asyncio_detailed(
    *,
    client: Union[AuthenticatedClient, Client],
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[Any, ErrorResponse, HTTPValidationError]]:
    """Restart the service

     Runs the management script 'restart' command. Returns an empty 200 on success, otherwise an error
    DTO.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[Any, ErrorResponse, HTTPValidationError]]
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
) -> Optional[Union[Any, ErrorResponse, HTTPValidationError]]:
    """Restart the service

     Runs the management script 'restart' command. Returns an empty 200 on success, otherwise an error
    DTO.

    Args:
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[Any, ErrorResponse, HTTPValidationError]
    """

    return (
        await asyncio_detailed(
            client=client,
            x_api_secret=x_api_secret,
        )
    ).parsed
