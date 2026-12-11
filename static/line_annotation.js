/* nprenet@gmail.com, 12/2024-01/2025
 *
 * Drawing tool for annotating charters.
 *
 * Interface:
 *
 * Selection 
 * 	- click to select a path		✓
 * 	- select path + 's' selects all paths smaller than current	✓
 * 	- Alt-click anywhere selects all paths  ✓
 * 	- Ctrl-click for multi-selection        ✓
 *	- In both cases, get out of other modes ✓
 * 
 * PathDrawingMode
 * 	- double-click
 * 		+ enters/exits the mode ✓
 * 		+ start/end the path    ✓
 * 	- click to add a segment	✓
 *
 * SegmentEditMode
 * 	- click to select a segment
 * 		+ color selection		✓
 * 		+ drag to move it		✓
 * 		+ 'd' to delete it		✓ 
 * 	- shift-ctrl-click to select a stroke and insert a segment on it ✓
 * 	- 't' to apply current stroke width of current selection to all segments ✓
 *
 * Path move/copy/merge
 * 	- Move a path or group of paths
 * 		+ move baseline vertically  (select + mouse drag)	✓ 
 * 		+ line wr/ baseline, vertically (select + up key)	✓
 * 		+ horizontally                           		needed?
 * 	- Copy one path or more (select; shift-drag)			✓ 
 * 	- Delete one or more selected paths (select; 'd')		✓
 * 	- Merge two or more selected paths (select; 'm|v|f')		✓
 * 	- Merge two or more selected paths (alt. alt-shift + drag)	✓
 * 	- Cut a path at given point (select point; 'c')			✓
 * 	- (optional) prevent overlaps when thickening lines		✓
 * 	- (optional) offset baselines                                   ✓
 * 	 
 * History:
 * 	- save history after:
 * 		+ segment or path addition
 * 		+ segment move
 * 	- cancel last N actions (use JSON export) x (buggy)
 *
 * Masks:
 * 	- export baseline mask ✓
 * 	- export polygon mask  ✓
 * 	- vertically sorted lines before export ✓
 * 	- import masks
  		+ centerline 		✓
 * 		+ stroke width		✓
 * 		+ polygon               ✓
 * 
 * Regions:
 * 	- paths and regions are loosely coupled
 * 	- no explicit association between a region and its paths except at export time
 * 	- a region is (almost) a rectangular path, that can be resized by hand
 * 	- at export time:
 * 	  - any path that intersects with an existing region is added to the list of lines for this region's serialization
 * 	  - the region is automatically resized to include the stray segments
 * 	  - any path that is not within a region is not exported (make that clearer in the interface)
 *
 * TODO:
 * 	- stats about line thickness
 //* 	- #bug: reproduce: start joining lines: when inadverdently passing in drawing mode (double-click), the joining path is not removed from canvas.
 * 	- bug: when joining paths, reorder not only the segments in the added path, but the segments in the resulting merged path.
 * 	- create region from scratch
 * 	- remove a region
*	- region-bounded view
* 		  
 *
 */

//paper.install(window);


//const AnnotationFlavours = Object.freeze({
//	plain: 0,
//	coreLines: 1,
//})

function annotateLines(){

	const canvas = document.getElementById("myCanvas");
	paper.setup(canvas);
	
	paper.settings.handleSize = 6;
	paper.settings.hitTolerance = 6;
	var scalingFactor = 1;

	var settings = {
		strokeWidth: 6,
		regionStrokeWidth: 10,
		alpha: 0.5,
		groundTruthColor: new Color(0,1,0,0.5),
		predictionColor: new Color(1,0,0,0.5),
		selectionColor: new Color(0,0,1,0.5),
		newLineColor: new Color(0,0.5,0.5,0.5),
		highlighterColor: new Color(1,1,0,0.5),
		baselineColor: new Color(.48,.04,0.08),
		issueColor: new Color(1,0,0,0.5),
		previewColor: new Color(0.5,0.5,0.5,0.5),
		fadedPreviewColor: new Color(0.5,0.5,0.5,0.3),
		regionColor: new Color(0.2,0.6,0.2,1.0),
		smoothing: false,
		overlapHandling: false,
		overlapScope: 3,
		overlapBuffer: 2,
	}

	var charter = null;
	var charterLayer = new Layer();
	var annotationLayer = new Layer();
	var contourLayer = new Layer();

	annotationLayer.activate()
	var paths = new Group();
	// a region box is a Path.Rectangle with an added 'paths' property
	// that points at the line it contains
	var regionBoxes = new Group();

	var joinPath = null;
	var currentPath = null;
	var currentSegmentIndex = -1;
	var currentSegmentHandle = null;
	var mergedPath = null;

	const Modes = Object.freeze({
		normal: 0,
		pathDrawing: 1,
		segmentEdit: 2,
		noPathCopy: 3,
		joinPath: 4,
		preview: 5
	});

	var mode=Modes.normal;

	function updateImg( file_url ){
		charterLayer.activate();
		charter = new Raster( file_url );
		charter.onLoad = function() {
			console.log(`Loaded image ${file_url}` )
			// the canvas display_size attribute is set in the containing template
			scalingFactor = canvas.display_size[1]/charter.height;
			charter.position = view.center;
			charter.fitBounds( view.bounds );
			view.draw();
			annotationLayer.activate()
			logState();
		}
	}


	function applySettings( settingDoc ){ 
		settings = { ...settings, ...settingDoc } ;
		for (const col of [ 'groundTruthColor', 'predictionColor', 'selectionColor', 'newLineColor', 'highlighterColor', 'issueColor', 'previewColor' ]){
			settings[col].alpha = settings.alpha;
		}
		previewMaskOn( false );
		console.log(settings)
	}

	function getSetting( key ){ return settings[key] }
	
	function logState(){
			console.log(
			"caller="+this+
			"\ncanvas.size="+[canvas.width, canvas.height]+
			"\ncharter.size="+[charter.width, charter.height]+
			`\nscalingFactor=${scalingFactor}` +
			`\nannotationLayer.active=${annotationLayer===project.activeLayer} (${annotationLayer.children.length}  children)` +
			`\ncharterLayer.active=${charterLayer===project.activeLayer} (${charterLayer.children.length} children)` +
			`\ncontourLayer.active=${contourLayer===project.activeLayer} (${contourLayer.children.length} children)` +
			`\npaths.children.length=${paths.children.length}` +
			`\npaths.children=${paths.children}` +
			`\npathDrawingMode=${mode==Modes.pathDrawing}` +
			`\nsegmentEditMode=${mode===Modes.segmentEdit}` +
			`\npreviewMode=${mode===Modes.preview}` +
			`\nannotationFlavour=${settings.annotationFlavour}` +
			`\nCopyOn=${mode!==Modes.noPathCopy}` +
			`\ncurrentSegmentIndex=${currentSegmentIndex}` +
			`\ncurrentSegmentHandle=${currentSegmentHandle}` +
			`\ncurrentPath=${currentPath}`); 
		console.log( paths.children )
	}

	updateImg( img_url );


	var importMask = ( pageData, type ) => {
		
		logState()
		console.log(pageData)
		if (!('regions' in pageData)){ console.log("Segmentation data empty: abort."); return }
		paths.removeChildren();
		regionBoxes.removeChildren();
		for (region of pageData['regions']){
			var regionCoords = region['coords'].map( (pt) => new Point(pt).multiply( scalingFactor));
			var regionPath = new Path.Rectangle( regionCoords[0], regionCoords[2] );
			regionPath.strokeWidth=settings.regionStrokeWidth;
			regionPath.strokeColor=settings.regionColor;
			regionBoxes.addChild( regionPath );
			for (line of region['lines']){
				var strokeWidth = settings.strokeWidth;
				// dealing with inherited metadata (Transkribus...)
				if ('centerline' in line){
					var p = new Path( line['centerline'].map( (pt) => new Point( pt ).multiply(scalingFactor)));
				} else {
					console.log("Warning: No centerline found →  using 'baseline' attribute.")
					var p = new Path( line['baseline'].map( (pt) => new Point( pt ).multiply(scalingFactor)));
				}
				paths.addChild( p );
				if ('x-height' in line){
					var strokeWidth = Math.round(line['x-height']*scalingFactor);
				} else {
					var strokeWidth = 5.0*scalingFactor;
				}
				currentPath = paths.children.at(-1);
				currentPath.strokeWidth=strokeWidth;
				if (settings.smoothing) currentPath.strokeJoin='round'
			} 
		}
		deselectAll();
	}


	var eraseMask = () => { paths.removeChildren(); }


	var previewVisualsAndOverlapCheck = (paths, selectFlag=true) => {
		console.log("previewVisual()")
		var sortedPaths = paths.children.filter( p => p.segments.length > 1).toSorted((p1, p2) => p1.segments[0].point.y - p2.segments[0].point.y );
		var copiedPaths = sortedPaths;
		var lineExportFunc = exportCoreLine 

		if (settings.overlapHandling){
			copiedPaths = [];
			for (const p of sortedPaths){
				p.strokeColor = settings.previewColor;
				const copy = p.clone(insert=false);
				copy.strokeWidth += settings.overlapBuffer;
				copiedPaths.push( copy );
			}
		}
		var checkContours = [] // just for checking: hidden
		var contours = []
		for (var p=0; p<copiedPaths.length; p++){ 
			if (settings.overlapHandling){
				checkContours.push( lineExportFunc(p, copiedPaths[p], false).contourPath);
				checkContours.at(-1).visible=false;
				//checkContours.at(-1).fillColor = settings.previewColor;
				copiedPaths[p].remove();
			}
			var contourDictionary = lineExportFunc(p, sortedPaths[p])
			var ct = contourDictionary.contourPath;
			ct.selected = true
			ct.fillColor = settings.previewColor;
			sortedPaths[p].selected=true

			var ect = contourDictionary.extContourPath;
			ect.selected=true
			ect.fillColor=settings.fadedPreviewColor;
		}
		if (settings.overlapHandling){
			for (var p=0; p<checkContours.length-1; p++){
				for (var nghbr=p+1; nghbr<checkContours.length && nghbr<=p+settings.overlapScope; nghbr++){
					if (checkContours[p].intersects( checkContours[nghbr])){
						console.log(`Polygons ${p} and ${nghbr} are ${settings.overlapBuffer} pixels apart.`)
						// when increasing line thickness: automatic deselection
						// of lines that are about to intersect
						if (! selectFlag){
							selectPath(sortedPaths[p], selectFlag);
							selectPath(sortedPaths[nghbr], selectFlag);
						// otherwise: simply highlight the lines
						} else { 
							sortedPaths[p].strokeColor=settings.issueColor;
							sortedPaths[p+1].strokeColor=settings.issueColor;
						}
					}
				}
			}
		}
	}


	var previewMaskOn = ( on ) => {
		if (on){
			if (mode===Modes.preview){ return } else { mode=Modes.preview }
			deselectAll();
			contourLayer.activate();
			previewVisualsAndOverlapCheck( paths, true); // true = overlapping paths are highlighted
			contourLayer.visible = true;	
			annotationLayer.activate();
		} else if (mode===Modes.preview) { 
			contourLayer.removeChildren(); 
			for (const p of paths.children){ selectPath(p,false);}
			mode = Modes.normal;
		}
	}

	var exportMask = () => {

		var pageData = {'image_filename': img_file, 'image_width': charter.width, 'image_height': charter.height } ;
		pageData['regions']=[];
		var lineData = [];
		var lineExportFunc = exportCoreLine;
		// sorting paths according to their vertical position
		var sortedPaths = paths.children.filter( p => p.segments.length > 1).toSorted((p1, p2) => p1.segments[0].point.y - p2.segments[0].point.y );
		contourLayer.activate()
		
		console.log(`Found ${regionBoxes.children.length} region boxes`)
		
		for (var r=0;  r<regionBoxes.children.length; r++){
			regionLines = []
			regionBox = regionBoxes.children[r];
			var [regMinX, regMinY, regMaxX, regMaxY] = pathBoundingBox( regionBox )
			var regionRect = rectangleFromRegionBox( regionBox );
			for (var p=0; p<sortedPaths.length; p++){
				var path = sortedPaths[p];
				var [pathMinX, pathMinY, pathMaxX, pathMaxY] = pathBoundingBox( path )
				if (regionRect.intersects( path.segments[0].point ) || regionRect.intersects( path.segments[path.segments.length-1].point )){
					contourDictionary = lineExportFunc(`r${r}l${p}`, path);
					var [ct,data] = [ contourDictionary['contourPath'], contourDictionary['data']] ; 
					ct.selected=true;
					if (data !== null){
					//lineData.push( data );
						regionLines.push( data );
						if (pathMinX < regMinX){ regMinX = pathMinX; }
						if (pathMinY < regMinY){ regMinY=pathMinY; }
						if (pathMaxX > regMaxX){ regMaxX=pathMaxX; }
						if (pathMaxY > regMaxY){ regMaxY=pathMaxY; }
					}
				}
			}
			regionBox.removeSegments();
			regionBox.add( new Point( regMinX, regMinY ), new Point( regMaxX, regMinY ), new Point( regMaxX, regMaxY ), new Point( regMinX, regMaxY) );
			regionData = exportRegionBox(r, regionBox );
			regionData['lines']=regionLines
			pageData['regions'].push( regionData );
		}
		annotationLayer.activate()
		mode = Modes.preview

		return pageData;
	}

	/* User interface */
	view.onDoubleClick = (ev) => {
		if (joinPath!==null){ joinPath.remove(); joinPath=null }
		if (mode === Modes.pathDrawing){
			mode=Modes.normal;
			var p = paths.children.at(-1);
			var pIdx = paths.children.length-1;
			if (p.segments.length===1){ paths.removeChildren( pIdx, pIdx+1 );}
			else {
				//if (settings.smoothing) p.smooth({type: 'geometric'});
				selectPath(p, false);
			}
			//historySave();
		} else {
			mode = Modes.pathDrawing;
			var path = new Path() ;
			path.strokeColor = settings.newLineColor;
			path.strokeWidth = settings.strokeWidth;
			//if (settings.smoothing) path.strokeCap = 'round';
			path.strokeJoin = 'round';
			selectPath(path, false);
			paths.addChild( path );
			paths.children.at(-1).add( ev.point ) ;
		};
	}

	view.onClick = (ev) => {

		//console.log(ev.point, ev.point.divide(scalingFactor))
		//eraseSegmentHandle();
		if (mode===Modes.preview){ previewMaskOn( false ) }
		if (mode===Modes.joinPath){
			mode=Modes.normal;
			joinPath.remove();
			mergedPath = null;
			return;
		}
		// append a segment to a path
		if (mode===Modes.pathDrawing && paths.children.length > 0){
			var p = paths.children.at(-1);
			p.add(ev.point);
			//if (settings.smoothing) p.smooth();
			return;
		}
		// after dragging/moving a node 
		if (mode===Modes.segmentEdit){
			logState()
			mode=Modes.normal;
			deselectAll();
			return
			//historySave();
		}
		// select all paths: alt-click
		if (ev.modifiers.alt){
			currentPath = null;
			for (const p of paths.children){ selectPath( p, true); } 
			return
		}
		// select one path or more
		pathHitResult = getHitPath( ev.point );
		if (pathHitResult !== null && ! ev.modifiers.shift){
			var p = pathHitResult.item;
			selectPath( p, true );
			if (currentPath !== null && ev.modifiers.control){ currentPath = null }
			// unless ctrl-click, current selection cancels existing ones
			if (! ev.modifiers.control ){
				for (const op of paths.children.filter((elt) => elt !== p )){ selectPath( op, false ) }
				for (const op of regionBoxes.children.filter((elt) => elt !== p )){ selectPath( op, false ) }
			}
		// or nothing
		} else {
			eraseSegmentHandle();
			mode=Modes.normal;
			for (const p of paths.children){ selectPath( p, false ); }
			for (const r of regionBoxes.children){ selectPath( r, false ); }
		}
	}

	view.onKeyUp = (ev) => { eraseSegmentHandle() }

	view.onKeyDown = (ev) => {
		if (Key.isDown('>')) {
			// check overlaps, deselect intersecting
			if (settings.overlapHandling){
				contourLayer.activate();
				contourLayer.visible=false;
				previewVisualsAndOverlapCheck( paths, true);
				contourLayer.removeChildren();
			}
			annotationLayer.activate();
			// increment
			for (const p of paths.children){ p.strokeWidth += (1*p.isSelected);}
			//historySave();
		} else if (Key.isDown('<')){
			for (const p of paths.children){ p.strokeWidth -= (1*p.isSelected*(p.strokeWidth>1)); }
			//historySave();
		} else if (Key.isDown('up')){
			ev.preventDefault()
			eraseSegmentHandle();
			for (const p of paths.children){ 
				p.translate( new Point(0, -1*p.isSelected)); 
			} 
		} else if (Key.isDown('down')){
			ev.preventDefault()
			if (currentSegmentHandle !== null){ currentSegmentHandle.remove(); }
			for (const p of paths.children){ 
				p.translate( new Point(0, 1*p.isSelected)) ; 
			} 
		} else if (Key.isDown('m') || Key.isDown('f') || Key.isDown('v')){
			mergePaths( paths.children.filter( (elt) => elt.isSelected ));
			deselectAll();
		} else if (Key.isDown('s')){
			selectPaths( p => p.length <= currentPath.length );
		} else if (Key.isDown('t')){
			for (const cp of paths.children.filter( p => p.stokeWidth !== currentPath.strokeWidth)){
				cp.strokeWidth = currentPath.strokeWidth;
			}
		} else if (Key.isDown('escape')){
			mode = Modes.normal;
			deselectAll();
		} else if (Key.isDown('c') ){
			if (currentPath !== null && currentPath.segments.length > 2 && currentSegmentIndex >=1 && currentSegmentIndex < currentPath.segments.length-1 ){
				paths.addChild( new Path( currentPath.segments.slice(currentSegmentIndex)));
				paths.children.at(-1).strokeColor=settings.newLineColor;
				paths.children.at(-1).strokeWidth=currentPath.strokeWidth;
				currentPath.segments.splice( currentSegmentIndex+1 );
			}
		} else if (Key.isDown('d') || Key.isDown('delete')){
			if (currentPath !== null){
				// delete box = region
				if (isRectangle( currentPath )){ 
					deleteBox( currentPath );
				// delete a segment in a path
				} else if (currentSegmentIndex > -1){
					currentPath.removeSegment( currentSegmentIndex );
					currentPath = null;
					currentSegmentIndex = -1;
					if (currentSegmentHandle !== null){ currentSegmentHandle.remove(); }
				} else {
					deletePath( currentPath );
					currentPath = null;
				}
				//historySave();
			} else { deletePaths( paths.children.filter((p)=>p.isSelected)); }
		} 
		// every key op happens on path
		currentSegmentIndex = -1;
		/*else if (ev.modifiers.control && Key.isDown('z')){ // buggy
			//historyRestore();
		}*/
	}
	
	view.onMouseDown = (ev) => {
		previewMaskOn( false );	

		var pathHitResult = getHitPath( ev.point );
		// moving selection for joining paths
		if (ev.modifiers.alt && ev.modifiers.shift){
			mode = Modes.joinPath;
			joinPath = new Path( [ ev.point ]);
			joinPath.strokeWidth=30;
			joinPath.strokeColor = settings.highlighterColor;
			return
		}

		// Edit a segment
		if (mode !== Modes.pathDrawing && pathHitResult !== null && (pathHitResult.type === 'segment' || pathHitResult.type==='stroke')){
			if (currentPath !== pathHitResult.item && currentSegmentHandle !== null){
				currentSegmentHandle.remove();
				currentSegmentHandle = null;
			}
			currentPath = pathHitResult.item;
			// clicking on a path node (="Segment") makes this node editable (drag)
			if (pathHitResult.type === 'segment'){
				currentSegmentIndex = pathHitResult.segment.index;
				// visual feedback after hitting the node
				if (currentSegmentHandle !== null){
					currentSegmentHandle.remove();
				}
				currentSegmentHandle = Marker(pathHitResult.segment.point, paper.settings.handleSize, 'red');
			// ctrl-clicking on a path stroke adds a node in the given position
			} else if ( pathHitResult.type === 'stroke' && ev.modifiers.control && ev.modifiers.shift){
				currentSegmentIndex = pathHitResult.location.curve.segment2.index;
				currentPath.insert( currentSegmentIndex, ev.point );
				//historySave();
			}
		}
	}	

	view.onMouseDrag = (ev) => { 
		eraseSegmentHandle();	
		if (mode===Modes.joinPath){
			var lastPt = joinPath.lastSegment.point
			joinPath.addSegment( lastPt.x+ev.delta.x, lastPt.y+ev.delta.y)
			var hitResult = getHitPath( ev.point)
			if (hitResult !== null && hitResult.item !== mergedPath){
				if (mergedPath === null){ mergedPath = hitResult.item }
				else {
					var allSegments = mergedPath.segments.concat(hitResult.item.segments).sort((s1,s2 ) => s1.point.x - s2.point.x );
					mergedPath.removeSegments();
					mergedPath.addSegments(allSegments);
					deletePath( hitResult.item )
				}
			}
			
		// copy the path
		} else if ( ev.modifiers.shift ){
			logState()
			var clones = [];
			var shapes = regionBoxes.children.concat(paths.children);
			if (mode !== Modes.noPathCopy){
				for (const s of shapes.filter((elt)=> elt.isSelected)){
					sc = s.clone();
					selectPath(s, false);
					selectPath(sc, true );
					clones.push(sc);
				}
				mode=Modes.noPathCopy;
				for (const c of clones ){
					if (isRectangle(c)){
						regionBoxes.addChild( c );
					} else {
						paths.addChild( c );
					}
				}
			}
			for (const p of shapes.filter((elt) => elt.isSelected)){
				p.translate(ev.delta);
			}
		// move a segment
		} else if (currentSegmentIndex >= 0){
			mode = Modes.segmentEdit;
			var segt = currentPath.segments[currentSegmentIndex];
			if ( isRectangle( currentPath )){
				var movingCorner = segt.point
				var oppositeCorner = currentPath.segments[(currentSegmentIndex+2)%4].point;
				//console.log(`Opposite corner has index ${(currentSegmentIndex+2)%4}: x=${oppositeCorner.x} y=${oppositeCorner.y}` );
				//console.log("movingCorner=" + movingCorner + " oppositeCorner=" + oppositeCorner )
				deleteBox( currentPath );
				currentPath = new Path.Rectangle( oppositeCorner,  new Point(movingCorner.x+ev.delta.x, movingCorner.y+ev.delta.y) )
				currentPath.strokeWidth=settings.regionStrokeWidth;
				currentPath.strokeColor=settings.regionColor;
				regionBoxes.addChild( currentPath );
			} else {
				//if (currentSegmentHandle !== null){ currentSegmentHandle.remove(); }
				//console.log(currentPath);
				currentPath.removeSegment( currentSegmentIndex );
				currentPath.insert( currentSegmentIndex, segt.point.x+ev.delta.x, segt.point.y+ev.delta.y);
			}
			//if (settings.smoothing) currentPath.smooth({type: 'geometric'});
		} else if (currentPath !== null){
			currentPath.translate( ev.delta );
		}
	}

	view.onMouseUp = (ev) => {
		if (mode === Modes.noPathCopy) mode = Modes.normal;
	}

	function selectPath( p, value ){
		if (value){
			p.selected = true;
			p.isSelected = true;
			p.strokeColor = settings.selectionColor;
		} else {
			p.selected = false;
			p.isSelected = false;
			if (isRectangle( p )){
				p.strokeColor = settings.regionColor;
			} else {
				p.strokeColor = settings.predictionColor;
			}
		}
	}

	function selectPaths( filter_func ){
		if (currentPath === null){ console.log("No current selection. Abort."); return }
		relevant = paths.children.filter( p => filter_func(p) );
		for (const p of relevant){ selectPath( p, true) }
		currentPath = null;
		currentSegmentIndex = -1;
	}

	function getHitPath( pt ){
		var hitResult = null;
		for (var p=0; p<regionBoxes.children.length; p++){
			hitResult = regionBoxes.children[p].hitTest( pt );
			if (hitResult !== null){
				regionBoxes.children[p].selected = true;
				console.log(hitResult);
				return hitResult;
			}
		}
		for (var p=0; p<paths.children.length; p++){
			hitResult = paths.children[p].hitTest( pt );
			if (hitResult !== null){
				paths.children[p].selected = true;
				break;
			}
		}
		return hitResult;
	}

	function eraseSegmentHandle(){
		if (currentSegmentHandle !== null){
			currentSegmentHandle.remove();
			currentSegmentHandle = null;
		}
	}

	function isRectangle( path ){
		return path._closed && path.segments.length==4;
	}

	function deselectAll(){
		for (const p of paths.children){ selectPath( p, false); }
		currentPath = null;
		currentSegmentIndex = -1;
	}

	function deletePath( path ){
		for (var p=0; p< paths.children.length; p++){ if (paths.children[p]===path){ break; } }
		paths.removeChildren(p, p+1)
	}

	function deleteBox( box ){
		for (var b=0; b< regionBoxes.children.length; b++){ if (regionBoxes.children[b]===box){ break; } }
		regionBoxes.removeChildren(b, b+1)
	}


	function deletePaths( ps ){
		var indicesToDelete = ps.map((p) => paths.children.findIndex((e) => e===p))
		for (const i of indicesToDelete.toSorted( (x,y) => y-x)){
			paths.removeChildren(i,i+1)
		}
	}

	function Marker (pt, diam, col) {
		var p = Path.Circle( pt, diam );
		p.fillColor=col;
		return p;
	};

	function markPath( p ){
		for (s of p.segments){ Marker( s.point, 6, 'red' ); }
	}


	function mergePaths( pths ){
		/* Join paths along the x-axis */
		if (pths.length < 2){ return null; }
		xSortedPaths = pths.toSorted( (p1, p2) => p1.segments[0].point.x - p2.segments[0].point.x ) 
		for (var pi=1; pi<xSortedPaths.length; pi++){
			xSortedPaths[0].addSegments( xSortedPaths[pi].segments )
		}
		deletePaths( xSortedPaths.slice(1));
	}

	function pathBoundingBox( path ){
		var xs = path.segments.map( (s) => s.point.x );
		var ys = path.segments.map( (s) => s.point.y );
		//console.log(xs)
		return [ Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
	}


	var toIntXY = function ( pt ){
		return [ Math.round(pt.x), Math.round(pt.y)] ;
	}

	var truncate_point = function (pt_arr, max_width, max_height) {
		if (pt_arr[0] < 0){ pt_arr[0] = 0; } 
		else if (pt_arr[0] >= charter.width){ pt_arr[0] = charter.width-1; }
		if (pt_arr[1] < 0){ pt_arr[1] = 0; }
		else if (pt_arr[1] >= charter.height){ pt_arr[1] = charter.height-1; }
		return pt_arr
	}


	/*
	 * Alternative, where we write
	 * - a path running on the centerline (no offset)
	 * - a thickness
	 * - a baseline
	 * - a 'core' polygon
	 * - a extended polygon that may overlap with other lines' polygons
	 * Note:
	 * - as with the other method, only the path's centerline and thickness 
	 *   are necessary when importing; the baseline and the polygon can be computed from both
	 * - there are no baseline offsets
	 * - the extended polygon is stored explicitly
	 *
	 */
	var exportCoreLine = function (id, p, flag=false){

		var corePolygon = buildContour(p) // implicit: contour has same width as p
		var extendedPolygon = buildContour(p, p.strokeWidth*2) // implicit: contour has same width as p
		var centerlineArray = p.segments.map( (s) => toIntXY(s.point.divide(scalingFactor)));
		centerlineArray = removeDuplicates( centerlineArray.map( pt => truncate_point( pt, charter.width, charter.height)))
		var boundaryArray = corePolygon.segments.map( s => toIntXY(s.point.divide(scalingFactor)));
		boundaryArray = removeDuplicates( boundaryArray.map( pt => truncate_point( pt, charter.width, charter.height)))
		var baselineArray = p.segments.map( s => toIntXY(s.point.add( new Point(0,p.strokeWidth/2)).divide(scalingFactor)))
		baselineArray = removeDuplicates( baselineArray.map( pt => truncate_point( pt, charter.width, charter.height)))

		//return { 'contourPath': corePolygon, 'extContourPath': extendedPolygon, data: { 'id': id, 'centerline': centerlineArray, 'baseline': baselineArray, 'coords': boundaryArray, 'ext_coords': extBoundaryArray, 'x-height': Math.round(p.strokeWidth/scalingFactor) }}
		return { 'contourPath': corePolygon, 'extContourPath': extendedPolygon, data: { 'id': id, 'centerline': centerlineArray, 'baseline': baselineArray, 'coords': boundaryArray, 'x-height': Math.round(p.strokeWidth/scalingFactor) }}

	}

	function removeDuplicates( arrayOfPairs ){
		var prec = arrayOfPairs[0]
		var streamlinedArray = [ arrayOfPairs[0] ]
		for (var i=1; i<arrayOfPairs.length; i++){
			//console.log(prec+" -- [" + arrayOfPairs[i][0] + ", " + arrayOfPairs[i][1] +"]")
			if (arrayOfPairs[i][0]==prec[0] && arrayOfPairs[i][1]==prec[1]){
				//console.log("Duplicate: ignored");
				//prec = arrayOfPairs[i];
				continue;
			} 
			streamlinedArray.push( arrayOfPairs[i] );
			prec = arrayOfPairs[i];
		}
		return streamlinedArray
	}


	var rectangleFromRegionBox = function( regbox ){
		return new Rectangle( regbox.segments[0].point, regbox.segments[2].point );
	}

	var exportRegionBox = function (id, regbox ){
		var regdata = { 'id': `r${id}`, 'coords': regbox.segments.map( (s) => toIntXY( s.point.divide(scalingFactor))), 'lines': [] };
		console.log(regdata);
		return regdata
	}

	function buildContour(p, width=null){
		if (p.segments.length < 2){ return null }
		if (width===null) width=p.strokeWidth;

		var pointsNorth = [];
		var pointsSouth = [];
		var contourPath = new Path();
		var baselinePath = new Path();

		var pt1 = p.segments[0].point;
		var pt2 = p.segments[1].point;       
		var vect = (pt2.subtract(pt1)).normalize( width/2);
		var endPt1 = pt1;//.subtract(vect.divide(2));
		var normalVect = vect.rotate(90);
		
		var vertebraLS = pt1.add(normalVect);
		//Marker( vertebraLS, 6, 'red' )
		var vertebraLN = pt1.subtract(normalVect);
		//Marker( vertebraLN, 6, 'green' )
		contourPath.add( vertebraLN );
		contourPath.insert(0, vertebraLS);

		var pt3 = p.segments.at(-2).point;
		var pt4 = p.segments.at(-1).point;       
		var vectEnd = (pt4.subtract(pt3)).normalize( width/2);
		var endPt2 = pt4;//.add(vectEnd.divide(2));
		var normalVectEnd = vectEnd.rotate(90);
		
		if (p.segments.length > 2){

			for (var i=1; i<p.segments.length-1; i++){
				var pt = p.segments[i].point;
				var ptL = p.segments[i-1].point;
				var ptR = p.segments[i+1].point;
				var vectL = (ptL.subtract(pt)).normalize(width/2);
				var vectR = (ptR.subtract(pt)).normalize(width/2);
				var alpha_rad = vectL.getAngleInRadians(vectR)
				var alpha_deg = vectL.getDirectedAngle(vectR)


				var alpha_rad_dir = alpha_deg * Math.PI / 360.0
				var sign = Math.abs(alpha_rad_dir)/alpha_rad_dir
				//console.log(`alpha=${alpha_deg}, width=${width/2}`);
				alpha_rad /= 2;
				
				var normalVect = vectL.subtract(vectR).normalize(width/2).rotate(90)
				if (settings.smoothing && ! isNaN(alpha_rad)){
					normalVect = vectL.subtract(vectR).normalize(width/(2*Math.sin(alpha_rad))).rotate(90);
					const radius = width/2;

					var d = width/Math.sin(alpha_rad)
					var normalVectS = normalVect.normalize( radius );
					var vertebraOuter = pt.subtract( normalVectS.multiply(sign) )
					var vertebraInner = vertebraOuter.add( normalVectS.normalize(d).multiply(sign))
					var vertebraOuterW = pt.subtract( normalVectS.rotate(90-alpha_deg/2))
					var vertebraOuterE = pt.subtract( normalVectS.rotate(alpha_deg/2-90))
					var vertebraInnerW = vertebraOuterW.add( normalVectS.normalize(d).multiply(sign))
					var vertebraInnerE = vertebraOuterE.add( normalVectS.normalize(d).multiply(sign))

//					Marker(vertebraInner, 4, "blue")
//					Marker(vertebraOuter, 4, "yellow")
//					Marker(vertebraOuterW, 4, "red")
//					Marker(vertebraOuterE, 4, "red")
//					Marker(vertebraInnerW, 4, "green")
//					Marker(vertebraInnerE, 4, "green")

					var vertebraesS = []
					var vertebraesN = []
					for (const v of [ vertebraOuterW, vertebraOuter, vertebraOuterE ]){ vertebraesS.push( v ) }
					for (const v of [ vertebraInnerW, vertebraInner, vertebraInnerE ]){ vertebraesN.push( v ) }
					if (sign < 0){	
						var tmp = vertebraesS;
						vertebraesS = vertebraesN;
						vertebraesN = tmp;
					}
					for (const v of vertebraesS) contourPath.insert(0, v);
					for (const v of vertebraesN) contourPath.add(v);
		
				} else {

					console.log(normalVect)
					var vertebraN = pt.add(normalVect);
					//Marker(vertebraN, 6, 'green')
					var vertebraS = pt.subtract(normalVect);
					contourPath.insert(0, vertebraS );
					contourPath.add( vertebraN );
				}
			}
		}
		var vertebraRS = pt4.add(normalVectEnd);
		var vertebraRN = pt4.subtract(normalVectEnd);
		//Marker( vertebraRS, 6, 'red' );
		//Marker( vertebraRN, 6, 'green' );
		contourPath.add( vertebraRN );
		contourPath.insert(0, vertebraRS );
		//baselinePath.add( vertebraRS );
		contourPath.insert( contourPath.segments.length/2, endPt1);
		contourPath.add( endPt2 );
		contourPath.closed = true;

		//if (settings.smoothing) contourPath.smooth({type: 'geometric'});

		return contourPath;
	}

	function historySave( op ){
		//console.log("historySave()");
		//history[historyCount++]=op;
	}

	function historyRestore(){
		console.log("historyRestore(): history.length = " + history.filter( (h) => h !== null ).length );
		var thisOpIndex = (historyCount-1) % HISTLENGTH;
		var previousOpIndex = (thisOpIndex - 1 + HISTLENGTH) % HISTLENGTH;
		var previousOp = history[previousOpIndex];
		if (previousOp !== null){
			//paper.project.importSVG( previousOp.svg );
			history[thisOpIndex]=null;
			historyCount--;
		}
		mode = Modes.normal;
	}


	/* exposed functions */
	return { 
		exportMask: exportMask, 
		importMask: importMask, 
		previewMaskOn: previewMaskOn,
		eraseMask: eraseMask,
		applySettings: applySettings,
		getSetting: getSetting, 
	}

}

