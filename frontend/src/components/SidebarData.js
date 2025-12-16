// sidebarData.js
import { FileChartColumn, Bot, Syringe, Microscope, Slice, BadgeCheck, Infinity, ChartSpline } from "lucide-react";

const sidebarSections = [
  { // Compliance Agent Section
    label: "Compliance Manager Agent",
    icon: <FileChartColumn className="w-5 h-5" />,
    description: `With the Compliance Manager AI Agent, easily manage Compliance Regulations, track product integrity, flag potential non-compliance events and prepare regulatory reports automatically. 
                  Benefits: 
                    - Improved Traceability
                    - Improved Data Integrity  
                    - Reduced Supplier Risk`,
    items: [
      {
        id: 1,
        title: "Cisco Compliance",
        path: "stores/CISCO-COMPLIANCE",
        file: "reports/Cisco_Compliance_Manager.csv",
        description:
          "The McKesson Sales Incentive Report outlines commission structures for selling medical products across categories like Electrodes, IV Therapy, Surgical Gloves, and Wound Closure. Sales reps earn tiered commissions under two plans. This report helps reps optimize their earnings based on product pricing and sales volume.",
        icon: <ChartSpline className="w-4 h-4 text-white/90" />
      },
    ]
  },  
  { // Inventory Manager Agent Section
      label: "Inventory Manager Agent",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `With Inventory Manager Agent, you can easily monitor stock levels, predict stockouts, recommend replenishment or stock transfers and manage safety stock levels. 
                    Benefits: 
                      - Early Stockout Warning
                      - Reduced Backorders 
                      - Reduced Supplier Risk`,
      items: [
        {
          id: 2,
          title: "Cisco Inventory",
          path: "stores/CISCO-INVENTORY",
          file: "/reports/Cisco_Inventory_Manager.csv",
          description:
            "Inventor report provides a comprehensive overview of the inventory management system, including stock levels, order history, and supplier information.",
          icon: <Bot className="w-4 h-4 text-white/90" />
        },
        {
          id: 3,
          title: "Foxconn Inventory",
          path: "stores/FOXCON-INVENTORY",
          file: "/reports/Foxconn_Inventory_Manager.csv",
          description:
            "Hugo is a next-generation robotic-assisted surgical system designed for minimally invasive procedures, enhancing precision and efficiency in the operating room.",
          icon: <Syringe className="w-4 h-4 text-white/90" />
        },
        {
          id: 4,
          title: "Solectron Inventory",
          path: "stores/SOLECTRON-INVENTORY",
          file: "/reports/Solectron_Inventory_Manager.csv",
          description:
            "Stealthstation is an advanced surgical navigation system that provides real-time imaging and guidance for complex neurosurgical and orthopedic procedures.",
          icon: <Microscope className="w-4 h-4 text-white/90" />
        }
      ]
    },
    { // Procurement Agent Section
      label: "Procurement Agent",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `With Procurement Manager Agent, you can easily generate Procurement Summary Reports, provide Vendor Selection Recommendations, monitor supplier performance and effectively negotiate contract renewals alerts.
                    Benefits: 
                      - Reduce procurement cycle times 
                      - Reduce component/material cost 
                      - Improve vendor compliance`,
      items: [
        {
          id: 5,
          title: "Cisco Procurement",
          path: "stores/CISCO-PROCUREMENT",
          file: "/reports/Cisco_Procurement_Manager.csv",
          description:
            "Infinity OCT report includes information on optical coherence tomography performance and applications.",
          icon: <Infinity className="w-4 h-4 text-white/90" />
        },
        {
          id: 6,
          title: "Foxconn Procurement",
          path: "stores/FOXCON-PROCUREMENT",
          file: "/reports/Foxconn_Procurement_Manager.csv",
          description:
            "PEAK Plasma Blade report covers precision cutting performance and efficiency.",
          icon: <Slice className="w-4 h-4 text-white/90" />
        },
        {
          id: 7,
          title: "Solectron Procurement",
          path: "stores/SOLECTRON-PROCUREMENT",
          file: "/reports/Solectron_Procurement_Manager.csv",
          description:
            "LigaSure Sealing report details the effectiveness and applications of LigaSure technology.",
          icon: <BadgeCheck className="w-4 h-4 text-white/90" />
        },
        {
          id: 8,
          title: "Rio Tinto Procurement",
          path: "stores/RIOTINTO",
          file: "/reports/RioTinto_Procurement_Manager.csv",
          description:
            "Rio Tinto Procurement report provides insights into procurement strategies and supplier performance.",
          icon: <BadgeCheck className="w-4 h-4 text-white/90" />
        },
        {
          id: 12,
          title: "Healthcare Agent",
          path: "stores/EVERGREEN-PROCUREMENT",
          file: "/reports/Evergreen_Hospital_Procurement_Agent_Input_Data.csv",
          description:
            "The Healthcare Agent report provides insights into healthcare operations and patient management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        }
      ]
    },
    { // Warehouse Manager Agent Section
      label: "Warehouse Manager Agent",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `Warehouse Manager Agent enables you to plan warehouse activities such as receiving, put-away, picking efficiently. You can predict labor needs, flag inventory anomalies and recommend warehouse layout optimizations, with simple commands.
                    Benefits:
                      - More Efficient operations 
                      - Reduced inventory errors 
                      - Improved SLA's`,
      items: [
        {
          id: 9,
          title: "Cisco Warehouse",
          path: "stores/CISCO-WAREHOUSE",
          file: "/reports/Cisco_Warehouse_Manager.csv",
          description:
            "The McKesson Sales Incentive Report outlines commission structures for selling medical products across categories like Electrodes, IV Therapy, Surgical Gloves, and Wound Closure. Sales reps earn tiered commissions under two plans. This report helps reps optimize their earnings based on product pricing and sales volume.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
        {
          id: 10,
          title: "Foxconn Warehouse",
          path: "stores/FOXCON-WAREHOUSE",
          file: "/reports/Foxconn_Warehouse_Manager.csv",
          description:
            "The McKesson Sales Incentive Report outlines commission structures for selling medical products across categories like Electrodes, IV Therapy, Surgical Gloves, and Wound Closure. Sales reps earn tiered commissions under two plans. This report helps reps optimize their earnings based on product pricing and sales volume.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
        {
          id: 11,
          title: "Solectron Warehouse",
          path: "stores/SOLECTRON-WAREHOUSE",
          file: "/reports/Solectron_Warehouse_Manager.csv",
          description:
            "The McKesson Sales Incentive Report outlines commission structures for selling medical products across categories like Electrodes, IV Therapy, Surgical Gloves, and Wound Closure. Sales reps earn tiered commissions under two plans. This report helps reps optimize their earnings based on product pricing and sales volume.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
      ]
    },
    { // Healthcare Agents Section
      label: "Healthcare Agents",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `Healthcare Agents provide insights into healthcare operations, patient management, and procurement processes. They help streamline healthcare workflows and improve patient care.
                    Benefits:
                      - Enhanced Patient Management
                      - Improved Healthcare Operations
                      - Streamlined Procurement Processes`,
      items: [
        {
          id: 14,
          title: "Healthcare Agent",
          file: "/reports/Evergreen_Hospital_Procurement_Agent_Input_Data.csv",
          description:
            "The Healthcare Agent report provides insights into healthcare operations and patient management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        }
      ]
    },
    { // Qorvo Agent Section
      label: "Qorvo Agent",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `AI Agents for Qorvo Pre-Sales and Order Management provide insights into pricing efficiency, partner performance, agreement utilization, and revenue leakage to accelerate decision making. Using these AI Agents, you can ensure
                      - Proactive Quote Expiry Alerts
                      - Margin Protection on Commissioned SKUs
                      - Dynamic Quota Usage Monitoring
                      - Automated Rebate & Agreement Renewal
                      - Sales Rep & Partner Performance Insights`,
      items: [
        {
          id: 16,
          title: "ZPL",
          path: "stores/ZPL",
          file: "/reports/zpl_code.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
        {
          id: 17,
          title: "Qorvo",
          path: "stores/QORVO",
          file: "/reports/qorvo_stg.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        } ,
        {
          id: 18,
          title: "Rebate Agreement",
          path: "stores/REBATE",
          file: "/reports/rebate_agreement.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        } ,
        {
          id: 19,
          title: "Pricing Agreement",
          path: "stores/PRICING",
          file: "/reports/pricing_agreement.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        } ,
        {
          id: 20,
          title: "Quotes Part",
          path: "stores/QUOTES-PART",
          file: "/reports/quotes_part.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        } ,
        {
          id: 21,
          title: "Commissions",
          path: "stores/COMISSIONS",
          file: "/reports/comissions.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        } ,
      ]
    },
    {
      label: "Store Agent",
      icon: <FileChartColumn className="w-5 h-5" />,
      description: `Store Agent provides insights into sales performance, customer management, and market trends. It helps optimize sales strategies and improve customer relationships.
                    Benefits:
                      - Enhanced Sales Performance
                      - Improved Customer Management
                      - Optimized Sales Strategies`,
      items: [
        {
          id: 22,
          title: "Sales",
          path: "stores/SALES",
          file: "/reports/sales.csv",
          description:
            "The Sales Agent report provides insights into sales performance and customer management.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
      ],
    },
    { // Old Reports Section
      label: "Old Reports",
      icon: <FileChartColumn className="w-5 h-5" />,
      items: [
        {
          id: 16,
          title: "Mazor X",
          file: "/reports/mazorxcsv.csv",
          description:
            "Mazor X Stealth Edition is an advanced robotic guidance system designed for spine surgeries, enhancing precision and reducing recovery time.",
          icon: <Bot className="w-4 h-4 text-white/90" />
        },
        {
          id: 17,
          title: "McKesson Sales Incentives",
          file: "/reports/mckesson.csv",
          description:
            "The McKesson Sales Incentive Report outlines commission structures for selling medical products across categories like Electrodes, IV Therapy, Surgical Gloves, and Wound Closure. Sales reps earn tiered commissions under two plans. This report helps reps optimize their earnings based on product pricing and sales volume.",
          icon: <ChartSpline className="w-4 h-4 text-white/90" />
        },
      ]
    },
    // { // Transportation Manager Agent Section
    //   label: "Transportation Manager Agent",
    //   icon: <FileChartColumn className="w-5 h-5" />,
    //   items: [
    //     {
    //       id: 4,
    //       title: "Placeholder",
    //       file: "reports/oarm.csv",
    //       description:
    //         "Arm report contains technical and operational details for the robotic arm system.",
    //       icon: <ClipboardPlus className="w-4 h-4 text-white/90" />
    //     },
    //     {
    //       id: 5,
    //       title: "Placeholder",
    //       file: "reports/midas.csv",
    //       description:
    //         "Midas report outlines performance and reliability insights for the Midas system.",
    //       icon: <HandHeart className="w-4 h-4 text-white/90" />
    //     },
    //     {
    //       id: 6,
    //       title: "Placeholder",
    //       file: "reports/pyramid.csv",
    //       description:
    //         "Pyramid report provides a detailed assessment of the Pyramid surgical system.",
    //       icon: <Pyramid className="w-4 h-4 text-white/90" />
    //     }
    //   ]
    // },
  ];

  export default sidebarSections;