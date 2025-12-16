const DEFAULT_SERVICE_ICON = "Layers";

const buildServiceGroupItem = (lineage, agentId, fallbackItem) => {
  const serviceTitle =
    lineage?.service_title || fallbackItem?.title || lineage?.service_id || "Service";
  const groupId = `service-${agentId || "agent"}-${lineage?.service_id || serviceTitle}`;

  return {
    id: groupId,
    title: serviceTitle,
    icon: DEFAULT_SERVICE_ICON,
    description:
      lineage?.service_role ||
      fallbackItem?.description ||
      `SAP Service ${serviceTitle}`,
    isServiceGroup: true,
    service_id: lineage?.service_id || null,
    service_title: serviceTitle,
    service_role: lineage?.service_role || null,
    service_url: lineage?.service_url || null,
    reports: [],
    entity_set_count: 0,
    sap_context: lineage || null,
  };
};

const groupItemsByService = (items = [], agentId) => {
  if (!Array.isArray(items) || items.length === 0) {
    return items || [];
  }

  const seenGroups = new Map();
  const transformed = [];

  items.forEach((item) => {
    const lineage = item?.sap_context;
    const serviceId = lineage?.service_id;

    if (!serviceId) {
      transformed.push(item);
      return;
    }

    const key = `${agentId || "agent"}::${serviceId}`;
    if (!seenGroups.has(key)) {
      const groupItem = buildServiceGroupItem(lineage, agentId, item);
      seenGroups.set(key, groupItem);
      transformed.push(groupItem);
    }

    const group = seenGroups.get(key);
    const childItem = {
      ...item,
      parentGroupId: group.id,
      parentAgentId: agentId,
    };
    group.reports.push(childItem);
    group.entity_set_count = group.reports.length;

    if (!group.icon || group.icon === DEFAULT_SERVICE_ICON) {
      group.icon = item.icon || DEFAULT_SERVICE_ICON;
    }
  });

  return transformed;
};

export const applyServiceGrouping = (sections = []) =>
  (Array.isArray(sections) ? sections : []).map((section) => {
    const nextSection = { ...section };
    nextSection.items = groupItemsByService(section.items, section.id);
    nextSection.children = Array.isArray(section.children)
      ? section.children.map((child) => ({
          ...child,
          items: groupItemsByService(child.items, child.id),
        }))
      : [];
    return nextSection;
  });

export default applyServiceGrouping;
