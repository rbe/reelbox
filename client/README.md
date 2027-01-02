# @rbe/reelbox-client

Typed fetch client for the Reelbox HTTP API. The contract is `shared/openapi.json` in the [reelbox](https://github.com/rbe/reelbox) repo.

The API is for machines we control. Requests do not carry the cookies of a site. When the API has a token file (`ORGME_TOKEN_FILE`), give its token as `token` to `createReelboxClient`. When `make run` of reelbox also starts the login service `rbe/orgme-login`, a program needs that token, because only a browser can sign in.

After a `client-vMAJOR.MINOR.PATCH` release, another repo depends on the published version. The version is that tag with the `client-v` prefix removed. For tag `client-v0.1.0`:

```json
"@rbe/reelbox-client": "0.1.0"
```

GitHub Packages also needs this line in `.npmrc`:

```
@rbe:registry=https://npm.pkg.github.com
```

```ts
import { createReelboxClient } from "@rbe/reelbox-client";

const reelbox = createReelboxClient({ baseUrl: "https://127.0.0.1:8450" });
const result = await reelbox.download({
  url: "https://example.com/video.mp4",
  dry_run: true,
});
```

The API speaks HTTPS only, with a self-signed certificate. Node trusts it when `NODE_EXTRA_CA_CERTS` names `~/.local/share/reelbox/tls/cert.pem`, or when `fetch` gets a dispatcher with that `ca`.

`result.exit_code` is the `./reelbox` status. `dry_run: true` prints the yt-dlp command and does not run it.
