from http import HTTPStatus
from typing import Any, Optional, Union

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.http_validation_error import HTTPValidationError
from ...types import UNSET, Response, Unset


def _get_kwargs(
    key_name: str,
    *,
    ext: Union[Unset, str] = "conf",
    x_api_secret: Union[Unset, str] = "",
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(x_api_secret, Unset):
        headers["X-API-Secret"] = x_api_secret

    params: dict[str, Any] = {}

    params["ext"] = ext

    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/keys/{key_name}".format(
            key_name=key_name,
        ),
        "params": params,
    }

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Optional[Union[Any, HTTPValidationError]]:
    if response.status_code == 200:
        response_200 = response.json()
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
) -> Response[Union[Any, HTTPValidationError]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    key_name: str,
    *,
    client: Union[AuthenticatedClient, Client],
    ext: Union[Unset, str] = "conf",
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[Any, HTTPValidationError]]:
    """Download a key file

     Returns the content of a key file. Supported extensions: .conf, .png, .vpnuri.

    Args:
        key_name (str):
        ext (Union[Unset, str]): File extension: conf, png or vpnuri. Default: 'conf'.
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[Any, HTTPValidationError]]
    """

    kwargs = _get_kwargs(
        key_name=key_name,
        ext=ext,
        x_api_secret=x_api_secret,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    key_name: str,
    *,
    client: Union[AuthenticatedClient, Client],
    ext: Union[Unset, str] = "conf",
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[Any, HTTPValidationError]]:
    """Download a key file

     Returns the content of a key file. Supported extensions: .conf, .png, .vpnuri.

    Args:
        key_name (str):
        ext (Union[Unset, str]): File extension: conf, png or vpnuri. Default: 'conf'.
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[Any, HTTPValidationError]
    """

    return sync_detailed(
        key_name=key_name,
        client=client,
        ext=ext,
        x_api_secret=x_api_secret,
    ).parsed


async def asyncio_detailed(
    key_name: str,
    *,
    client: Union[AuthenticatedClient, Client],
    ext: Union[Unset, str] = "conf",
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[Any, HTTPValidationError]]:
    """Download a key file

     Returns the content of a key file. Supported extensions: .conf, .png, .vpnuri.

    Args:
        key_name (str):
        ext (Union[Unset, str]): File extension: conf, png or vpnuri. Default: 'conf'.
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[Any, HTTPValidationError]]
    """

    kwargs = _get_kwargs(
        key_name=key_name,
        ext=ext,
        x_api_secret=x_api_secret,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    key_name: str,
    *,
    client: Union[AuthenticatedClient, Client],
    ext: Union[Unset, str] = "conf",
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[Any, HTTPValidationError]]:
    """Download a key file

     Returns the content of a key file. Supported extensions: .conf, .png, .vpnuri.

    Args:
        key_name (str):
        ext (Union[Unset, str]): File extension: conf, png or vpnuri. Default: 'conf'.
        x_api_secret (Union[Unset, str]):  Default: ''.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[Any, HTTPValidationError]
    """

    return (
        await asyncio_detailed(
            key_name=key_name,
            client=client,
            ext=ext,
            x_api_secret=x_api_secret,
        )
    ).parsed
