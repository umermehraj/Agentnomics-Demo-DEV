export default function ReportTable({ columns, data }) {
  return (
    <div className="min-w-max overflow-x-auto">
      <table className="min-w-max text-sm text-left table-auto border-separate border-spacing-y-1">
        <thead>
          <tr className="bg-gray-50 text-gray-700">
            {columns.map((col, i) => (
              <th key={i} className="px-4 py-2 font-semibold text-xs uppercase tracking-wide">
                {col.Header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row, rowIdx) => (
            <tr
              key={rowIdx}
              className="bg-white hover:bg-blue-50 transition rounded shadow-sm"
            >
              {columns.map((col, colIdx) => {
                const cellValue = row[col.accessor];
                const isSKU = col.Header.toLowerCase().includes("sku");

                // Alternate column background
                const colBg = colIdx % 2 === 1 ? "bg-gray-100" : "";

                return (
                  <td key={colIdx} className={`px-4 py-3 text-gray-800 ${colBg}`}>
                    {isSKU ? (
                      <span className="inline-block px-2 py-1 text-blue-600 bg-blue-100 rounded-full text-xs font-medium">
                        {cellValue}
                      </span>
                    ) : (
                      cellValue
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}