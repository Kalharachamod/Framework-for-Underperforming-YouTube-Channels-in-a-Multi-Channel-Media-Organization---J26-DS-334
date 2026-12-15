import { Card, TableWrap } from "../../../components/common/ui";
import { int, num } from "../../../utils/format";
import type { ChannelIndicators, Indicators } from "../api";

export const INDICATOR_HEADERS = ["Views per subscriber", "Views per day", "Likes per 1,000 views", "Comments per 1,000 views"];

export function IndicatorCells({ values: v }: { values: Indicators }) {
  return (
    <>
      <td className="c1-num">{num(v.views_per_subscriber, 4)}</td>
      <td className="c1-num">{v.views_per_day !== null && v.views_per_day >= 100 ? int(v.views_per_day) : num(v.views_per_day, 1)}</td>
      <td className="c1-num">{num(v.likes_per_1000_views, 1)}</td>
      <td className="c1-num">{num(v.comments_per_1000_views, 2)}</td>
    </>
  );
}

export function IndicatorNote() {
  return (
    <p className="muted c1-note"><strong>Descriptive only:</strong> these are known only after publishing, 7 days later, and the model
      does not use them. A dash means YouTube gave no count (for example, comments hidden) or the video had no views. Rates of videos
      with few views jump around, and YouTube rounds subscriber counts.</p>
  );
}

export function ChannelIndicatorTable({ channels }: { channels: ChannelIndicators[] }) {
  return (
    <Card title="Normalized indicators per channel"
      info="Raw views cannot be compared between a large and a small channel. These indicators can: each is the median over the channel's videos, 7 days after publishing.">
      <TableWrap label="Median indicators per channel after 7 days">
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Channel</th>
              <th scope="col" className="c1-num">Videos</th>
              {INDICATOR_HEADERS.map((h) => <th scope="col" className="c1-num" key={h}>{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {channels.map((c) => (
              <tr key={c.channel_id}>
                <th scope="row">{c.channel_name}</th>
                <td className="c1-num">{int(c.videos)}</td>
                <IndicatorCells values={c} />
              </tr>
            ))}
          </tbody>
        </table>
      </TableWrap>
      <IndicatorNote />
    </Card>
  );
}
