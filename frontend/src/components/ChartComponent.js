import { ResponsiveContainer, BarChart, XAxis, YAxis, Tooltip, Bar } from "recharts";

function ChartComponent({ data }) {
  return (
    <div className="w-full px-2 sm:px-4 md:px-0 my-4">
      <ResponsiveContainer width="100%" height={300}>
        <BarChart
          data={data}
          margin={{ top: 10, right: 20, left: 10, bottom: 40 }}
        >
          <XAxis
            dataKey="name"
            stroke="#000"
            angle={-30}
            textAnchor="end"
            interval={0}
            height={60}
          />
          <YAxis stroke="#000" />
          <Tooltip />
          <Bar dataKey="price" fill="#0693e3" name="Price (USD)" />
          <Bar dataKey="leadTime" fill="#8ed1fc" name="Lead Time (Days)" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default ChartComponent;