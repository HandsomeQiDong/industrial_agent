-- Preserve existing category IDs, templates and disabled states.
INSERT INTO public.equipment_categories(name) VALUES
 ('熔炼设备'), ('造型设备'), ('制芯设备'), ('浇注设备'), ('清理设备'), ('热处理设备'),
 ('机械加工设备'), ('检验检测设备'), ('起重运输设备'), ('环保除尘设备'), ('动力辅助设备'), ('其他设备')
ON CONFLICT (name) DO NOTHING;
