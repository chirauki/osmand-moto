import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.PrintWriter;
import java.io.RandomAccessFile;
import java.util.*;

import net.osmand.binary.BinaryMapIndexReader;
import net.osmand.binary.RouteDataObject;
import net.osmand.data.LatLon;
import net.osmand.router.RoutePlannerFrontEnd;
import net.osmand.router.RouteResultPreparation.RouteCalcResult;
import net.osmand.router.RouteSegmentResult;
import net.osmand.router.RoutingConfiguration;
import net.osmand.router.RoutingContext;
import net.osmand.util.MapUtils;

/**
 * Calculates a route with OsmAnd's Java router (standard A*, no HH shortcuts) for one or more
 * profiles of a routing config, and prints distance, time, a curviness index and the distance
 * per road type and road ref. Also writes one GPX per profile.
 *
 * Usage: java -cp "<mapcreator>/lib/*:build" RouteCompare <routing.xml> <map.obf[,map2.obf]>
 *            <lat1,lon1> <lat2,lon2> <outDir> <profile> [profile ...]
 */
public class RouteCompare {

	public static void main(String[] args) throws Exception {
		String config = args[0];
		String[] maps = args[1].split(",");
		LatLon start = parse(args[2]);
		LatLon end = parse(args[3]);
		File outDir = new File(args[4]);
		outDir.mkdirs();

		RoutingConfiguration.Builder builder;
		try (InputStream is = new FileInputStream(config)) {
			builder = RoutingConfiguration.parseFromInputStream(is, config, new RoutingConfiguration.Builder());
		}
		BinaryMapIndexReader[] readers = new BinaryMapIndexReader[maps.length];
		for (int i = 0; i < maps.length; i++) {
			readers[i] = new BinaryMapIndexReader(new RandomAccessFile(maps[i], "r"), new File(maps[i]));
		}

		for (int p = 5; p < args.length; p++) {
			String profile = args[p];
			RoutingConfiguration rc = builder.build(config + "/" + profile,
					new RoutingConfiguration.RoutingMemoryLimits(2048, 2048), new LinkedHashMap<>());
			RoutePlannerFrontEnd planner = new RoutePlannerFrontEnd();
			planner.setHHRoutingConfig(null); // standard routing, as the phone with "Standard" method
			RoutingContext ctx = planner.buildRoutingContext(rc, null, readers,
					RoutePlannerFrontEnd.RouteCalculationMode.NORMAL);
			RouteCalcResult res = planner.searchRoute(ctx, start, end, null);
			if (res == null || !res.isCorrect()) {
				System.out.println(profile + ": no route " + (res == null ? "" : res.getError()));
				continue;
			}
			report(profile, res.getList(), new File(outDir, profile + ".gpx"));
		}
	}

	private static void report(String profile, List<RouteSegmentResult> route, File gpx) throws Exception {
		double dist = 0, time = 0;
		Map<String, Double> byHighway = new TreeMap<>();
		Map<String, Double> byRef = new HashMap<>();
		List<LatLon> pts = new ArrayList<>();
		for (RouteSegmentResult s : route) {
			RouteDataObject o = s.getObject();
			double d = s.getDistance();
			dist += d;
			time += s.getSegmentTime();
			String hw = o.getHighway() == null ? "?" : o.getHighway().replace("_link", "");
			byHighway.merge(hw, d, Double::sum);
			String ref = o.getRef(null, false, true);
			if (ref == null || ref.isEmpty()) {
				ref = "(" + hw + ")";
			}
			byRef.merge(ref, d, Double::sum);
			int step = s.isForwardDirection() ? 1 : -1;
			for (int i = s.getStartPointIndex(); i != s.getEndPointIndex() + step; i += step) {
				pts.add(new LatLon(MapUtils.get31LatitudeY(o.getPoint31YTile(i)),
						MapUtils.get31LongitudeX(o.getPoint31XTile(i))));
			}
		}
		System.out.printf("%n== %s: %.1f km, %d:%02d h, curviness %.0f deg/km%n", profile, dist / 1000,
				(int) (time / 3600), (int) (time % 3600 / 60), curviness(pts, dist));
		System.out.print("   by type:");
		for (Map.Entry<String, Double> e : byHighway.entrySet()) {
			System.out.printf(" %s %.0f%%", e.getKey(), 100 * e.getValue() / dist);
		}
		System.out.print("\n   main roads:");
		byRef.entrySet().stream().sorted((a, b) -> Double.compare(b.getValue(), a.getValue()))
				.filter(e -> e.getValue() > 2000).limit(12)
				.forEach(e -> System.out.printf(" %s %.0f km,", e.getKey(), e.getValue() / 1000));
		System.out.println();
		writeGpx(profile, pts, gpx);
	}

	/** Sum of absolute heading changes per km, ignoring vertices closer than 15 m (noise). */
	private static double curviness(List<LatLon> pts, double dist) {
		List<LatLon> f = new ArrayList<>();
		for (LatLon p : pts) {
			if (f.isEmpty() || MapUtils.getDistance(f.get(f.size() - 1), p) >= 15) {
				f.add(p);
			}
		}
		double sum = 0;
		for (int i = 2; i < f.size(); i++) {
			double a1 = bearing(f.get(i - 2), f.get(i - 1));
			double a2 = bearing(f.get(i - 1), f.get(i));
			double d = Math.abs(a2 - a1) % 360;
			sum += d > 180 ? 360 - d : d;
		}
		return sum / (dist / 1000);
	}

	private static double bearing(LatLon a, LatLon b) {
		double la1 = Math.toRadians(a.getLatitude()), la2 = Math.toRadians(b.getLatitude());
		double dl = Math.toRadians(b.getLongitude() - a.getLongitude());
		return Math.toDegrees(Math.atan2(Math.sin(dl) * Math.cos(la2),
				Math.cos(la1) * Math.sin(la2) - Math.sin(la1) * Math.cos(la2) * Math.cos(dl)));
	}

	private static void writeGpx(String name, List<LatLon> pts, File f) throws Exception {
		try (PrintWriter w = new PrintWriter(f, "UTF-8")) {
			w.println("<?xml version=\"1.0\" encoding=\"UTF-8\"?>");
			w.println("<gpx version=\"1.1\" creator=\"osmand-moto RouteCompare\" xmlns=\"http://www.topografix.com/GPX/1/1\">");
			w.println("<trk><name>" + name + "</name><trkseg>");
			for (LatLon p : pts) {
				w.printf(Locale.US, "<trkpt lat=\"%.6f\" lon=\"%.6f\"/>%n", p.getLatitude(), p.getLongitude());
			}
			w.println("</trkseg></trk></gpx>");
		}
	}

	private static LatLon parse(String s) {
		String[] p = s.split(",");
		return new LatLon(Double.parseDouble(p[0]), Double.parseDouble(p[1]));
	}
}
