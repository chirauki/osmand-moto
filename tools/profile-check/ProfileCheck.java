import java.io.FileInputStream;
import java.io.InputStream;
import java.util.*;

import net.osmand.binary.BinaryMapRouteReaderAdapter.RouteRegion;
import net.osmand.binary.RouteDataObject;
import net.osmand.router.GeneralRouter;
import net.osmand.router.RoutingConfiguration;

/**
 * Loads an OsmAnd routing config with OsmAnd's own parser and prints, for each
 * profile, the effective speed (km/h) per road type, computed as BinaryRoutePlanner does:
 * min(maxSpeed, clamp(speed, minSpeed, maxSpeed) * priority). Segment cost is distance divided
 * by this value, so it shows how much each profile prefers each road type.
 *
 * Usage: java -cp "<mapcreator>/lib/*:." ProfileCheck <routing.xml> [param=true ...]
 */
public class ProfileCheck {

	private static final String[][] ROADS = {
			{"highway", "motorway"}, {"highway", "trunk"}, {"highway", "primary"},
			{"highway", "secondary"}, {"highway", "tertiary"}, {"highway", "unclassified"},
			{"highway", "residential"}, {"highway", "track"},
	};

	public static void main(String[] args) throws Exception {
		RoutingConfiguration.Builder builder;
		try (InputStream is = new FileInputStream(args[0])) {
			builder = RoutingConfiguration.parseFromInputStream(is, args[0], new RoutingConfiguration.Builder());
		}
		Map<String, String> params = new HashMap<>();
		for (int i = 1; i < args.length; i++) {
			String[] kv = args[i].split("=", 2);
			params.put(kv[0], kv.length > 1 ? kv[1] : "true");
		}

		RouteRegion region = new RouteRegion();
		int id = 0;
		for (String[] road : ROADS) {
			region.initRouteEncodingRule(id++, road[0], road[1]);
		}

		System.out.printf("%-14s %5s", "profile", "max");
		for (String[] road : ROADS) {
			System.out.printf(" %12s", road[1]);
		}
		System.out.println();
		for (Map.Entry<String, GeneralRouter> e : builder.getAllRouters().entrySet()) {
			GeneralRouter router = e.getValue().build(params);
			String name = e.getKey().substring(e.getKey().lastIndexOf('/') + 1);
			System.out.printf("%-14s %5.0f", name, router.getMaxSpeed() * 3.6);
			for (int i = 0; i < ROADS.length; i++) {
				RouteDataObject way = new RouteDataObject(region);
				way.types = new int[] {i};
				if (!router.acceptLine(way)) {
					System.out.printf(" %12s", "no access");
					continue;
				}
				float priority = router.defineSpeedPriority(way, true);
				// Same formula as BinaryRoutePlanner.calculateTimeWithObstacles (Java and native)
				float effective = Math.min(router.defineRoutingSpeed(way, true) * priority, router.getMaxSpeed());
				System.out.printf(" %5.0f (%4.2f)", effective * 3.6, priority);
			}
			System.out.println();
		}
		System.out.println("Values: effective km/h (priority)");
	}
}
