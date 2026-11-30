Dust2 官方小地图（overview / radar）

de_dust2.png、de_dust2_light.png 取自 Awpy 1.2.3（https://github.com/pnxenopoulos/awpy，MIT 许可）打包的地图图片；
原始素材版权属于 Valve（Counter-Strike），本项目仅用于非商业的课程汇报与教学展示。

坐标变换（游戏坐标 → 1024×1024 像素）：
    px = (X − pos_x) / scale,  py = (pos_y − Y) / scale,  pos_x = −2476, pos_y = 3239, scale = 4.4
CS2 的 Dust2 与 CS:GO 使用相同的 overview 参数。2026-11-30 用 40,000 个真实 CT/T 位置（cs2-s-tier-demos）叠加核对，
点全部落在可走区域内，没有偏移。实现见 analysis/plotstyle.py 的 draw_radar / radar_xy。
