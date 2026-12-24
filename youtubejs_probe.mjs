import { Innertube } from "youtubei.js";

const ids = ["JFRcXhduO2I", "dQw4w9WgXcQ"];
for (const id of ids) {
  try {
    const yt = await Innertube.create();
    const info = await yt.getBasicInfo(id, { client: "IOS" });
    const status = info.playability_status?.status ?? "UNKNOWN";
    const reason = info.playability_status?.reason ?? "";
    const formats = info.streaming_data?.adaptive_formats ?? [];
    const hls = Boolean(info.streaming_data?.hls_manifest_url);
    const first = formats.find((f) => f.url);
    let streamHead = "NO_DIRECT_URL";
    if (first?.url) {
      try {
        const response = await fetch(first.url, { method: "HEAD", signal: AbortSignal.timeout(15000) });
        streamHead = String(response.status);
      } catch (error) {
        streamHead = "HEAD_ERROR:" + error.message;
      }
    }
    console.log(JSON.stringify({
      id, status, reason,
      title: info.basic_info?.title ?? null,
      duration: info.basic_info?.duration ?? null,
      adaptive_formats: formats.length,
      hls,
      direct_stream_url: Boolean(first?.url),
      stream_head: streamHead
    }));
  } catch (error) {
    console.log(JSON.stringify({ id, error: error.message, name: error.name }));
  }
}
