import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from "recharts";

export default function ChartRenderer({ chartType, title, x, y, xlabel, ylabel }) {
  if (chartType !== "bar") return null;

  const data = x.map((label, i) => ({
    [xlabel || "x"]: label,
    [ylabel || "y"]: parseFloat(String(y[i]).replace(/[^0-9.]/g, "")) || 0,
  }));

  return (
    <div className="w-full max-w-xl p-4 bg-white border rounded shadow">
      <h3 className="text-base font-semibold mb-2">{title}</h3>
      <ResponsiveContainer width="100%" height={300}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey={xlabel || "x"} />
          <YAxis />
          <Tooltip />
          <Bar dataKey={ylabel || "y"} fill="#3b82f6" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
